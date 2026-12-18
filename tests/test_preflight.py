import base64
import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

import preflight
from storyboard import template

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
                       "+A8AAQUBAScY42YAAAAASUVORK5CYII=")


class Preflight(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.image = Path(temp.name) / "private.png"
        self.image.write_bytes(PNG)
        self.doc = template()
        self.doc["title"] = "test"
        self.doc["sources"]["S1"].update(origin="draft", rights="original", evidence="v1")
        self.doc["characters"]["C1"].update(name="actor", appearance="blue",
            reference_sha256=hashlib.sha256(PNG).hexdigest())
        first = self.doc["shots"][0]
        first.update(visual="private visual", script="private script")
        self.doc["shots"].extend([dict(first, id="B", cast=[]), dict(first, id="C")])

    def test_once_per_actor_and_no_private_fields(self):
        with patch.object(preflight, "check_image", wraps=preflight.check_image) as check:
            result = preflight.preview(self.doc, {"C1": self.image})
            check.assert_called_once()
        self.assertEqual([row["id"] for row in result["queue"]], ["A01", "B", "C"])
        self.assertFalse(result["held"])
        self.assertNotIn("private", json.dumps(result))

    def test_independent_holds_and_original_times(self):
        self.doc["sources"]["S2"] = dict(origin="notes", rights="pending")
        self.doc["characters"]["C1"]["sources"] = ["S2"]
        self.image.write_bytes(PNG + b"changed")
        result = preflight.preview(self.doc, {"C1": self.image})
        self.assertEqual(result["queue"], [dict(id="B", start_ms=5000, end_ms=10000)])
        self.assertEqual(result["held"][0], dict(id="A01", images={"C1": "mismatch"},
                                                 pending_sources=["S2"]))
        self.image.write_bytes(PNG)
        self.assertEqual(len(preflight.preview(self.doc, {"C1": self.image})["held"]), 2)

    def test_missing_and_unregistered(self):
        self.assertEqual(preflight.preview(self.doc, {})["held"][0]["images"]["C1"], "missing")
        del self.doc["characters"]["C1"]["reference_sha256"]
        self.assertEqual(preflight.preview(self.doc, {})["held"][0]["images"]["C1"], "unregistered")

    def test_invalid_files(self):
        with patch.object(preflight, "MAX_IMAGE", len(PNG)-1):
            self.assertEqual(preflight.check_image(self.image, "x"), "oversize")
        self.image.write_bytes(b"invalid")
        self.assertEqual(preflight.check_image(self.image, "x"), "format")
        for name in ("//server/share", r"\\server\share"):
            with self.assertRaises(ValueError):
                preflight.local_file(Path(name))

    def test_cli(self):
        path = self.image.with_name("board.json")
        path.write_text(json.dumps(self.doc), encoding="utf-8-sig")
        args = ["--file", str(path)]
        image = ["--image", "C1", str(self.image)]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(preflight.main(args), 2)
            self.assertEqual(preflight.main(args + image), 0)
            for extra in [image + image, ["--image", "C2", str(self.image)]]:
                with self.assertRaises(SystemExit) as error:
                    preflight.main(args + extra)
                self.assertEqual(error.exception.code, 1)
