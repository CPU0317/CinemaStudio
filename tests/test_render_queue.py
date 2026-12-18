import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest

from render_queue import update
from storyboard import template


class QueueTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.doc = template()
        self.doc["title"] = "test"
        self.doc["characters"]["C1"].update(name="actor", appearance="blue")
        self.doc["sources"]["S1"].update(origin="draft", rights="original", evidence="v1")
        shot = self.doc["shots"][0]
        shot.update(visual="private text", cast=[])
        self.doc["shots"].append(dict(shot, id="A02"))

    def act(self, action, token=None):
        return update(self.doc, {}, action, token, self.folder)

    def copy_cli(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("render_queue.py", "preflight.py", "storyboard.py"):
            shutil.copy(root / name, self.folder)
        return str(self.folder / "render_queue.py")

    def test_cli_shares_queue_across_working_directories(self):
        story = self.folder / "story.json"
        story.write_text(json.dumps(self.doc), encoding="utf-8")
        cmd = [sys.executable, self.copy_cli(), "claim", "--file", str(story)]
        other = self.folder / "other"
        other.mkdir()
        first = subprocess.run(cmd, cwd=self.folder, timeout=15, capture_output=True, check=True)
        self.assertTrue(json.loads(first.stdout)["claimed"])
        second = subprocess.run(cmd, cwd=other, timeout=15, capture_output=True)
        self.assertEqual(second.returncode, 1)
        self.assertFalse((other / "output").exists())

    def test_recovery_keeps_completed_and_invalidates_lease(self):
        one = self.act("claim")["claimed"]
        self.act("finish", one)
        two = self.act("claim")["claimed"]
        self.act("recover", two)
        three = self.act("claim")["claimed"]
        with self.assertRaises(ValueError):
            self.act("finish", two)
        jobs = self.act("finish", three)["jobs"]
        self.assertEqual([(j["state"], j["attempts"]) for j in jobs], [("done", 1), ("done", 2)])
        self.assertIsNone(self.act("claim")["claimed"])
        self.assertNotIn(b"private text", (self.folder / "rehearsal.sqlite3").read_bytes())

    def test_pause_fail_retry(self):
        token = self.act("claim")["claimed"]
        self.act("pause")
        self.act("fail", token)
        self.assertTrue(self.act("status")["paused"])
        self.act("retry", token)
        with self.assertRaises(ValueError):
            self.act("claim")
        self.act("resume")
        self.assertEqual(self.act("claim")["jobs"][0]["attempts"], 2)

    def test_revision_isolation(self):
        token = self.act("claim")["claimed"]
        self.doc["shots"][0]["script"] = "changed"
        self.assertEqual(self.act("status")["jobs"][0]["attempts"], 0)
        with self.assertRaises(ValueError):
            self.act("finish", token)

    def test_held_skipped(self):
        self.doc["shots"][0]["cast"] = ["C1"]
        state = self.act("claim")
        self.assertEqual(state["held"][0]["id"], "A01")
        self.assertEqual(state["jobs"][1]["state"], "running")

    def test_one_claim_across_connections(self):
        def claim(_):
            try:
                return self.act("claim")["claimed"]
            except ValueError:
                return None
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(t) for t in pool.map(claim, range(2))), 1)

    def test_changed_image_prevents_finish(self):
        import hashlib
        path = self.folder / "example.png"
        data = b"\x89PNG\r\n\x1a\nfixture"
        path.write_bytes(data)
        self.doc["characters"]["C1"]["reference_sha256"] = hashlib.sha256(data).hexdigest()
        self.doc["shots"][0]["cast"] = ["C1"]
        images = {"C1": path}
        token = update(self.doc, images, "claim", folder=self.folder)["claimed"]
        path.write_bytes(data + b"changed")
        with self.assertRaises(ValueError):
            update(self.doc, images, "finish", token, self.folder)
        self.assertEqual(self.act("status")["jobs"][0]["state"], "running")
        self.act("recover", token)
        self.assertEqual(self.act("status")["jobs"][0]["state"], "waiting")

    def test_corrupted_snapshot_blocks_claim(self):
        import sqlite3
        from contextlib import closing
        self.act("status")
        with closing(sqlite3.connect(self.folder / "rehearsal.sqlite3")) as db, db:
            db.execute("UPDATE jobs SET state='running' WHERE position=0")
        with self.assertRaises(ValueError):
            self.act("claim")

    def test_restart_in_another_process(self):
        cli = self.copy_cli()
        path = self.folder / "board.json"
        path.write_text(json.dumps(self.doc), encoding="utf-8")

        def run(*args):
            cmd = [sys.executable, cli, "--file", str(path), *args]
            return json.loads(subprocess.check_output(cmd, cwd=self.folder, timeout=15))

        token = run("claim")["claimed"]
        self.assertEqual(run("status")["jobs"][0]["token"], token)
        run("recover", "--token", token)
        next_job = run("claim")
        self.assertNotEqual(next_job["claimed"], token)
        self.assertEqual(next_job["jobs"][0]["attempts"], 2)
