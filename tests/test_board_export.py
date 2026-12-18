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
