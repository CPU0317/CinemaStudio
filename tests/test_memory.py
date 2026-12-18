import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import preflight
from storyboard import template

MIB = 2**20


def stats():
    return {"devices": [{"type": "cuda", "name": "private device",
                         "vram_total": 12288*MIB, "vram_free": 8192*MIB}],
            "system": {"argv": ["private path"], "ram_total": 32768*MIB, "ram_free": 16384*MIB}}


class MemoryCheck(unittest.TestCase):
    def setUp(self):
        self.report = dict(preview_only=True, queue=[{"id": "A1"}],
                           held=[{"id": "A2", "images": {"C1": "missing"}}])

    def check(self, data, minimum=8192, ram=None):
        with patch("history._local_json", return_value=data) as read:
            result = preflight.check_memory(self.report, minimum, ram)
            read.assert_called_once_with("/system_stats")
        self.assertNotIn("private", json.dumps(result))
        return result

    def test_boundary_and_round_down(self):
        data = stats()
        ok = self.check(data, ram=16384)
        self.assertEqual(ok["queue"], self.report["queue"])
        self.assertFalse(ok["memory"]["reasons"])
        data["devices"][0]["vram_free"] -= 1
        data["devices"].append(stats()["devices"][0])
        low = self.check(data, ram=16385)
        self.assertEqual(low["memory"]["vram"]["free_mib"], 8191)
        self.assertFalse(low["queue"])
        self.assertEqual(low["held"][0], self.report["held"][0])
        self.assertEqual(low["held"][1]["memory"], ["vram_low", "ram_low"])
        self.assertEqual(len(self.report["queue"]), 1)

    def test_malformed_and_cpu_never_pass(self):
        for value in [True, None, -1, 12289*MIB, 8192.0, "private"]:
            data = stats()
            data["devices"][0]["vram_free"] = value
            self.assertEqual(self.check(data)["memory"]["reasons"], ["vram_unavailable"])
        for data in [None, {}, {"devices": []}, {"devices": [{"type": "cpu"}, *stats()["devices"]]}]:
            self.assertFalse(self.check(data)["queue"])

    def test_optional_host_memory(self):
        data = stats()
        del data["system"]
        self.assertTrue(self.check(data)["queue"])
        self.assertEqual(self.check(data, ram=1)["memory"]["reasons"], ["ram_unavailable"])

    def test_bad_limits_no_request(self):
        with patch("history._local_json") as read:
            for args in [(0,), (-1,), (True,), (1, 0), (2**43,)]:
                with self.assertRaises(ValueError):
                    preflight.check_memory(self.report, *args)
            read.assert_not_called()

    def test_cli_offline_and_timeout(self):
        project = template()
        project["title"] = "title"
        project["characters"] = {}
        project["sources"]["S1"].update(origin="source", rights="original", evidence="v1")
        project["shots"][0].update(visual="private visual", cast=[])
        with tempfile.TemporaryDirectory() as tmp:
            board = Path(tmp) / "board.json"
            board.write_text(json.dumps(project), encoding="utf-8")
            args = ["--file", str(board)]
            with patch("history._local_json", side_effect=TimeoutError("private")) as read:
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(preflight.main(args), 0)
                read.assert_not_called()
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(preflight.main(args + ["--min-free-vram-mib", "1"]), 2)
                self.assertNotIn("private", out.getvalue())
                self.assertFalse(json.loads(out.getvalue())["queue"])
                read.assert_called_once_with("/system_stats")
