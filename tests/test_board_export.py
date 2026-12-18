import json
from pathlib import Path
import shutil
import subprocess
import unittest

from storyboard import build, unique


class BoardExport(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is required for the UI fixture")
    def test_editor_export(self):
        check = Path(__file__).resolve().parents[1] / "check.cjs"
        raw = subprocess.check_output(["node", str(check), "--board-json"], timeout=20)
        project = json.loads(raw, object_pairs_hook=unique)
        board = build(project)
        self.assertEqual(board["blocked_shots"], ["A2", "A1"])
        self.assertEqual(board["duration_ms"], 4000)
        self.assertEqual(board["timeline"][1]["start_ms"], 2500)
        self.assertEqual(board["timeline"][1]["script"], "누구세요?")

    @unittest.skipUnless(shutil.which("node"), "Node is required for the UI fixture")
    def test_cast_and_multiple_sources(self):
        check = Path(__file__).resolve().parents[1] / "check.cjs"
        raw = subprocess.check_output(["node", str(check), "--cast-json"], timeout=20)
        project = json.loads(raw, object_pairs_hook=unique)
        board = build(project)
        self.assertEqual(board["blocked_shots"], ["A3", "A1"])
        actor, direct, clear = board["timeline"]
        self.assertEqual(actor["cast"], ["C1"])
        self.assertEqual(actor["pending_sources"], ["S2"])
        self.assertEqual(direct["sources"], ["S1", "S2"])
        self.assertEqual(clear["pending_sources"], [])
