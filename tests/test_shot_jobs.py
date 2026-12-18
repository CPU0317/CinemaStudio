import io
from contextlib import redirect_stdout
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from shot_jobs import check_all, main, track
from storyboard import template

ONE = "12345678-1234-4321-8123-123456789abc"
TWO = "12345678-1234-4321-8123-123456789abd"


class ShotJobs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "영상 #1"
        self.project = template()
        self.project["title"] = "private title"
        self.project["characters"]["C1"].update(name="actor", appearance="blue")
        self.project["sources"]["S1"].update(origin="draft", rights="original", evidence="v1")
        self.project["shots"][0].update(visual="private visual")
        self.project["shots"].append(dict(self.project["shots"][0], id="A02"))

    def run_job(self, job=None, attempt=1, shot="A01"):
        return track(self.project, shot, attempt, job, self.folder)

    def test_registration_and_conflicts(self):
        with patch("shot_jobs.local_job") as read:
            self.assertEqual(self.run_job(ONE), self.run_job(ONE))
            with self.assertRaises(ValueError):
                self.run_job(TWO)
            with self.assertRaises(sqlite3.IntegrityError):
                self.run_job(ONE, shot="A02")
            self.run_job(TWO, 2)
            read.assert_not_called()
            read.return_value = "unknown"
            self.assertEqual(self.run_job(), dict(shot="A01", attempt=1, state="unknown"))
            read.assert_called_once_with(ONE)
            self.run_job(attempt=2)
            read.assert_called_with(TWO)
        self.assertNotIn(b"private", (self.folder / "shot_jobs.sqlite3").read_bytes())
        self.assertFalse((self.folder / "rehearsal.sqlite3").exists())

    def test_missing_and_changed_board(self):
        with patch("shot_jobs.local_job") as read:
            with self.assertRaises(sqlite3.Error):
                self.run_job()
            self.assertFalse(self.folder.exists())
            self.run_job(ONE)
            self.project["title"] += " changed"
            with self.assertRaises(ValueError):
                self.run_job()
            read.assert_not_called()

    def test_invalid_registration(self):
        for args in [("../bad",), (ONE, 0), (ONE, 2**63), (ONE, 1, "other")]:
            with self.assertRaises(ValueError):
                self.run_job(*args)
        self.assertFalse(self.folder.exists())

    def test_concurrent_writers(self):
        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(self.run_job, job) for job in (ONE, TWO)]
        self.assertCountEqual([type(f.exception()) for f in futures], [type(None), ValueError])

    def test_restart(self):
        self.folder.mkdir()
        root = Path(__file__).resolve().parents[1]
        for name in ("shot_jobs.py", "history.py", "preflight.py", "storyboard.py"):
            shutil.copy(root / name, self.folder)
        board = self.folder / "story.json"
        board.write_text(json.dumps(self.project), encoding="utf-8")
        cmd = [sys.executable, str(self.folder / "shot_jobs.py"), "register", "--file",
               str(board), "--shot", "A01", "--attempt", "1", "--job", ONE]
        out = subprocess.check_output(cmd, cwd=self.folder.parent, timeout=10)
        self.assertEqual(json.loads(out), dict(shot="A01", attempt=1, state="registered"))
        with patch("history._local_json", return_value={"queue_running": [[1, ONE]],
                                                        "queue_pending": []}):
            result = track(self.project, "A01", 1, folder=self.folder / "output")
        self.assertEqual(result["state"], "running")

    def test_batch_order_privacy_and_counts(self):
        self.run_job(TWO, 2)
        self.run_job(ONE)
        third = TWO[:-1] + "e"
        self.run_job(third, shot="A02")
        queue = {"queue_running": [[1, TWO]], "queue_pending": [[2, third]]}
        with patch("history._local_json", side_effect=[queue, {}]) as read:
            result = check_all(self.project, self.folder)
        self.assertEqual([c.args[0] for c in read.call_args_list], ["/queue", "/history/" + ONE])
        self.assertEqual(result["counts"], {"unknown": 1, "running": 1, "pending": 1})
        self.assertEqual(result["unregistered"], [])
        self.assertEqual([(r["shot"], r["attempt"], r["state"]) for r in result["attempts"]],
                         [("A01", 1, "unknown"), ("A01", 2, "running"), ("A02", 1, "pending")])
        for secret in (ONE, TWO, third, "private"):
            self.assertNotIn(secret, json.dumps(result))

    def test_batch_empty_and_other_revision(self):
        with patch("history._local_json") as read:
            result = check_all(self.project, self.folder)
            self.assertEqual(result["unregistered"], ["A01", "A02"])
            self.assertFalse(self.folder.exists())
            self.run_job(ONE)
            self.project["title"] += " changed"
            newer = check_all(self.project, self.folder)
            self.assertNotEqual(newer.pop("revision"), result.pop("revision"))
            self.assertEqual(newer, result)
            read.assert_not_called()

    def test_batch_partial_failure(self):
        self.run_job(ONE)
        self.run_job(TWO, 2)
        queue = {"queue_running": [], "queue_pending": []}
        failed = {TWO: {"status": {"completed": False, "status_str": "error"}}}
        with patch("history._local_json", side_effect=[queue, TimeoutError(), failed]):
            result = check_all(self.project, self.folder)
        self.assertEqual(result["counts"], {"unavailable": 1, "failed": 1})
        self.assertEqual(result["unregistered"], ["A02"])
        with patch("history._local_json", side_effect=ConnectionRefusedError()) as read:
            self.assertEqual(check_all(self.project, self.folder)["counts"], {"unavailable": 2})
            read.assert_called_once_with("/queue")

    def test_batch_deadline_keeps_queue_results(self):
        self.run_job(ONE)
        self.run_job(TWO, 2)
        queue = {"queue_running": [[1, TWO]], "queue_pending": []}
        with patch("history._local_json", return_value=queue) as read, \
                patch("shot_jobs.time.monotonic", side_effect=[0, 31]):
            result = check_all(self.project, self.folder)
        self.assertEqual(result["counts"], {"unchecked": 1, "running": 1})
        read.assert_called_once_with("/queue")

    def test_batch_cli_partial_exit(self):
        self.run_job(ONE)
        board = self.folder / "story.json"
        board.write_text(json.dumps(self.project), encoding="utf-8")
        out = io.StringIO()
        with patch("shot_jobs.check_all", side_effect=lambda p: check_all(p, self.folder)), \
                patch("history._local_json", side_effect=TimeoutError("private")), \
                redirect_stdout(out), self.assertRaises(SystemExit) as raised:
            main(["check-all", "--file", str(board)])
        self.assertEqual(raised.exception.code, 2)
        self.assertEqual(json.loads(out.getvalue())["counts"], {"unavailable": 1})
        self.assertNotIn("private", out.getvalue())

    @unittest.skipUnless(shutil.which("node"), "Node required for revision comparison")
    def test_editor_revision(self):
        script = Path(__file__).resolve().parents[1] / "check.cjs"
        raw = subprocess.check_output(["node", str(script), "--revision-json"], timeout=20)
        fixture = json.loads(raw)
        report = check_all(fixture["project"], self.folder)
        self.assertEqual(report["revision"], fixture["revision"])
