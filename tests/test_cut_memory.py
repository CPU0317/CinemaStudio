import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cut_memory
from quality import CUES

JOB = "12345678-1234-4321-8123-123456789abc"
RUN = {"queue_running": [[1, JOB, "private"]], "queue_pending": []}
WAIT = {"queue_running": [], "queue_pending": [[1, JOB]]}
EMPTY = {"queue_running": [], "queue_pending": []}
DONE = {JOB: {"status": {"completed": True, "status_str": "success"}}}


def stats(free, ram=None):
    data = {"devices": [{"type": "cuda", "vram_total": 12288 << 20, "vram_free": free}]}
    if ram is not None:
        data["system"] = {"ram_total": 32768 << 20, "ram_free": ram << 20, "argv": ["private"]}
    return data


class Observation(unittest.TestCase):
    def setUp(self):
        sleep = patch("cut_memory.time.sleep")
        self.addCleanup(sleep.stop)
        sleep.start()

    def observe(self, responses):
        with patch("history._local_json", side_effect=responses) as read:
            result = cut_memory.observe("forest", 1, JOB, 60)
            self.assertEqual(read.call_count, len(responses))
        self.assertNotIn(JOB, json.dumps(result))
        self.assertNotIn("private", json.dumps(result))
        return result

    def test_pending_two_samples_then_success(self):
        r = self.observe([WAIT, RUN, stats((4096 << 20)-1, 20000), RUN,
                          RUN, stats(6000 << 20, 12000), RUN, EMPTY, DONE])
        self.assertEqual((r["samples"], r["ram_samples"], r["discarded"]), (2, 2, 0))
        self.assertEqual((r["peak_vram_mib"], r["peak_ram_mib"]), (8193, 20768))
        self.assertEqual(r["state"], "succeeded")
        self.assertNotIn("elapsed_ms", r)

    def test_overlap_and_changed_job(self):
        busy = dict(RUN, queue_running=[[1, JOB], [2, "other"]])
        other = dict(RUN, queue_running=[[2, "other"]])
        r = self.observe([busy, RUN, stats(0, 0), other, EMPTY, DONE])
        self.assertEqual((r["samples"], r["discarded"]), (0, 2))
        self.assertIsNone(r["peak_vram_mib"])
        self.assertIsNone(r["peak_ram_mib"])

    def test_partial_disconnect(self):
        r = self.observe([RUN, stats(0), RUN, TimeoutError("private")])
        self.assertEqual(r["state"], "unavailable")
        self.assertEqual(r["peak_vram_mib"], 12288)
        self.assertIsNone(r["peak_ram_mib"])

    def test_timeout_and_interrupt(self):
        with patch("cut_memory.time.monotonic", side_effect=[0, 0, 1, 61, 61]):
            self.assertEqual(self.observe([WAIT])["state"], "timeout")
        self.assertEqual(self.observe([KeyboardInterrupt()])["state"], "stopped")

    def test_invalid_arguments_offline(self):
        with patch("history._local_json") as read:
            for args in [("forest", 0, JOB, 3), ("other", 1, JOB, 3),
                         ("forest", 1, "../", 3), ("forest", 1, JOB, 0)]:
                with self.assertRaises(ValueError):
                    cut_memory.observe(*args)
            read.assert_not_called()

    def test_six_scenes_and_repeat(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cut_memory, "OUTPUT", Path(tmp)):
            for scene in CUES:
                args = ["--scene", scene, "--job", JOB, "--attempt", "1"]
                with redirect_stdout(io.StringIO()), patch("history._local_json", side_effect=[
                        RUN, stats(0, 14000), RUN, EMPTY, DONE, EMPTY, {}]):
                    self.assertEqual(cut_memory.main(args), 0)
                    self.assertEqual(cut_memory.main(args), 2)
            reports = [json.loads(p.read_text()) for p in Path(tmp).glob("*.json")]
            self.assertEqual(len(reports), 12)
            self.assertEqual({r["scene"] for r in reports if r["samples"]}, set(CUES))

    def test_failure_keeps_sample_and_signals_review(self):
        failed = {JOB: {"status": {"completed": False, "status_str": "error"}}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(cut_memory, "OUTPUT", Path(tmp)):
            with redirect_stdout(io.StringIO()) as out, patch("history._local_json", side_effect=[
                    RUN, stats(0, 14000), RUN, EMPTY, failed]):
                code = cut_memory.main(["--scene", "lake", "--job", JOB, "--attempt", "2"])
            self.assertEqual(code, 2)
            result = json.loads(out.getvalue())
            self.assertEqual((result["state"], result["samples"]), ("failed", 1))
