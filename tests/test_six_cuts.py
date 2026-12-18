import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from six_cuts import main, summarize, template


def attempt(outcome="kept", consistency=True, ms=1000, vram=9000):
    return dict(elapsed_ms=ms, peak_vram_mib=vram, peak_ram_mib=18000,
                outcome=outcome, consistency=consistency)


class SixCuts(unittest.TestCase):
    def test_blank(self):
        report = summarize(template("manual"))
        self.assertEqual(len(report["missing_kept"]), 6)
        for key in ("ms_per_kept", "keep_rate", "peak_vram_mib"):
            self.assertIsNone(report["total"][key])

    def test_retries_and_weighting(self):
        data = template("simulation")
        for scene in data["scenes"]:
            data["scenes"][scene] = [attempt()]
        data["scenes"]["forest"] = [attempt("failed", None, 2000, 11000),
                                    attempt("rejected", False), attempt()]
        report = summarize(data)
        self.assertEqual(report["source"], "simulation")
        self.assertEqual(report["missing_kept"], [])
        self.assertAlmostEqual(report["scenes"]["forest"]["keep_rate"], 1/3)
        self.assertEqual(report["total"], dict(attempts=8, kept=6, failed=1,
            inconsistent=1, elapsed_ms=9000, peak_vram_mib=11000,
            peak_ram_mib=18000, keep_rate=.75, ms_per_kept=1500))

    def test_no_extrapolation(self):
        data = template("manual")
        data["scenes"]["forest"] = [attempt()]
        data["scenes"]["lake"] = [attempt("failed", None)]
        report = summarize(data)
        self.assertIn("lake", report["missing_kept"])
        self.assertIsNone(report["total"]["ms_per_kept"])

    def test_invalid_entries(self):
        data = template("simulation")
        for bad in [attempt(ms=True), attempt(vram=-1), attempt("failed"),
                    attempt("kept", False), attempt(consistency=1), attempt("other"), {}]:
            data["scenes"]["forest"] = [bad]
            with self.assertRaises(ValueError):
                summarize(data)
        del data["scenes"]["forest"]
        with self.assertRaises(ValueError):
            summarize(data)

    def test_local_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "output" / "record.json"
            args = ["--file", str(path)]
            main(args + ["--init", "simulation"])
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(args + ["--init", "manual"])
            with redirect_stdout(io.StringIO()) as out:
                main(args)
            self.assertEqual(json.loads(out.getvalue())["source"], "simulation")
            path.write_text('{"source":"manual",' + path.read_text(encoding="utf-8")[1:],
                            encoding="utf-8")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(args)
