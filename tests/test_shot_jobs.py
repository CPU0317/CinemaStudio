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

from shot_jobs import track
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
