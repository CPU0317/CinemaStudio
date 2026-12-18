import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from storyboard import build, main, template


def fixture():
    doc = template()
    doc["title"] = "시험"
    doc["sources"]["S1"].update(origin="직접 작성", rights="original", evidence="초안 1")
    doc["characters"]["C1"].update(name="여행자", appearance="남색 외투")
    doc["shots"][0].update(visual="문을 연다", script="도착했다.")
    doc["shots"].append(dict(doc["shots"][0], id="A02", duration_ms=2500,
                             visual="빈 복도", script="", cast=[]))
    return doc


class Storyboard(unittest.TestCase):
    def test_timing_and_silence(self):
        board = build(fixture())
        self.assertEqual(board["duration_ms"], 7500)
        self.assertEqual(board["blocked_shots"], [])
        first, second = board["timeline"]
        self.assertEqual(first["start_ms"], 0)
        self.assertEqual(first["end_ms"], second["start_ms"])
        self.assertEqual(second["end_ms"], 7500)
        self.assertEqual(second["script"], "")

    def test_character_source_propagation(self):
        doc = fixture()
        doc["sources"]["S2"] = dict(origin="의상 자료", rights="licensed", evidence=" ")
        doc["characters"]["C1"]["sources"] = ["S2"]
        self.assertEqual(build(doc)["blocked_shots"], ["A01"])
        doc["sources"]["S2"]["evidence"] = "사용 승인서"
        self.assertEqual(build(doc)["blocked_shots"], [])
        doc["sources"]["S2"]["rights"] = "pending"
        self.assertEqual(build(doc)["timeline"][0]["pending_sources"], ["S2"])

    def test_invalid_shot(self):
        for change in [dict(id="A02"), dict(duration_ms=True), dict(duration_ms=0),
                       dict(cast=["C2"]), dict(sources=[]), dict(sources=["S2"]),
                       dict(cast=["C1", "C1"]), dict(visual=" ")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                doc = fixture()
                doc["shots"][0].update(change)
                build(doc)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()):
            path = Path(folder) / "story.json"
            args = ["--file", str(path)]
            self.assertEqual(main(args + ["--init"]), 0)
            doc = fixture()
            doc["sources"]["S1"]["rights"] = "pending"
            path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8-sig")
            with self.assertRaises(SystemExit):
                main(args + ["--init"])
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(args), 2)
            self.assertEqual(json.loads(out.getvalue())["blocked_shots"], ["A01", "A02"])
            path.write_text('{"title":"x",' + json.dumps(doc)[1:], encoding="utf-8")
            with self.assertRaises(SystemExit) as failure:
                main(args)
            self.assertEqual(failure.exception.code, 1)

    def test_pilot_timing_only(self):
        doc = fixture()
        doc["shots"] = [dict(doc["shots"][0], id=str(i)) for i in range(120)]
        board = build(doc)
        self.assertEqual(board["duration_ms"], 600000)
        self.assertEqual(board["timeline"][-1]["start_ms"], 595000)

    def test_optional_image_digest(self):
        doc = fixture()
        actor = doc["characters"]["C1"]
        actor["reference_sha256"] = "a0" * 32
        self.assertEqual(build(doc)["blocked_shots"], [])
        for bad in ("file.png", "a" * 63, "x" * 64, None, 42):
            actor["reference_sha256"] = bad
            with self.assertRaises(ValueError):
                build(doc)
