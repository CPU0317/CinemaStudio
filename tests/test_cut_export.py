"""Exercise the calculator's exported JSON against the Python reader."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from six_cuts import summarize, unique_keys


class CutExport(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is required for the UI fixture")
    def test_simulated_export(self):
        check = Path(__file__).resolve().parents[1] / "check.cjs"
        raw = subprocess.check_output(["node", str(check), "--cuts-json"], timeout=20)
        report = summarize(json.loads(raw, object_pairs_hook=unique_keys))
        self.assertEqual(report["source"], "simulation")
        self.assertEqual(report["missing_kept"], [])
        self.assertEqual(report["scenes"]["forest"]["inconsistent"], 1)
        total = report["total"]
        self.assertEqual(total["attempts"], 9)
        self.assertEqual(total["failed"], 1)
        self.assertEqual(total["kept"], 6)
        self.assertAlmostEqual(total["ms_per_kept"], 10000 / 6)

    @unittest.skipUnless(shutil.which("node"), "Node is required for the UI fixture")
    def test_memory_import_keeps_manual_decisions(self):
        check = Path(__file__).resolve().parents[1] / "check.cjs"
        raw = subprocess.check_output(["node", str(check), "--memory-json"], timeout=20)
        report = summarize(json.loads(raw, object_pairs_hook=unique_keys))
        self.assertEqual(report["source"], "simulation")
        self.assertEqual(report["total"]["kept"], 0)
        forest = report["scenes"]["forest"]
        self.assertEqual(forest["elapsed_ms"], 555)
        self.assertEqual(forest["peak_vram_mib"], 8500)
        self.assertEqual(forest["peak_ram_mib"], 18000)

    @unittest.skipUnless(shutil.which("node"), "Node is required for the UI fixture")
    def test_resume_and_append(self):
        check = Path(__file__).resolve().parents[1] / "check.cjs"
        raw = subprocess.check_output(["node", str(check), "--resumed-json"], timeout=20)
        log = json.loads(raw, object_pairs_hook=unique_keys)
        report = summarize(log)
        self.assertEqual(report["source"], "simulation")
        self.assertEqual(report["total"]["attempts"], 10)
        self.assertEqual(report["total"]["elapsed_ms"], 12222)
        self.assertEqual(report["total"]["kept"], 6)
        self.assertEqual([row["outcome"] for row in log["scenes"]["forest"]],
                         ["failed", "rejected", "kept", "rejected"])

    @unittest.skipUnless(shutil.which("node"), "Node is required for the UI fixture")
    def test_settings_roundtrip(self):
        check = Path(__file__).resolve().parents[1] / "check.cjs"
        raw = subprocess.check_output(["node", str(check), "--settings-json"], timeout=20)
        log = json.loads(raw, object_pairs_hook=unique_keys)
        report = summarize(log)
        self.assertEqual(report["total"]["attempts"], 10)
        self.assertEqual(report["settings"], {
            "model": "Model_A-1", "width": 1280, "height": 704, "seconds": 5})
        for patch in ({"width": True}, {"height": 0}, {"seconds": 61},
                      {"model": "../path"}, {"extra": 1}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                summarize(dict(log, settings={**log["settings"], **patch}))

    @unittest.skipUnless(shutil.which("node"), "Node is required for the UI fixture")
    def test_optional_frame_count(self):
        check = Path(__file__).resolve().parents[1] / "check.cjs"
        raw = subprocess.check_output(["node", str(check), "--frames-json"], timeout=20)
        log = json.loads(raw, object_pairs_hook=unique_keys)
        self.assertEqual(summarize(log)["settings"]["frames"], 121)
        for value in (True, 0, -1, None, 1.5, "121", 2**53):
            log["settings"]["frames"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                summarize(log)
