import json
from pathlib import Path
import shutil
import subprocess
import unittest
from history import summarize

def job(end):
    return {"status":{"status_str":"success","completed":True,"messages":[
        ["execution_start",{"timestamp":1000}],["execution_success",{"timestamp":end}]]}}

class History(unittest.TestCase):
    def test_median(self):
        self.assertEqual(summarize({"a":job(4000),"b":job(2000)}),
                         dict(reasons=dict(cached=0, failed=0, incomplete=0, invalid=0),count=2,skipped=0,median_seconds=2,total_seconds=4))
    def test_invalid(self):
        self.assertIsNone(summarize({"a":None,"b":job(999),"c":job(True)})["median_seconds"])
    def test_skips_cache(self):
        item=job(4000)
        item["status"]["messages"].append(["execution_cached",{"nodes":["1"]}])
        self.assertEqual(summarize({"a":item})["skipped"],1)
    def test_failure(self):
        item=job(4000)
        item["status"]["status_str"]="error"
        self.assertEqual(summarize({"a":item})["count"],0)
    def test_format(self):
        with self.assertRaises(ValueError):
            summarize([])
    def test_rejection_breakdown(self):
        cached = job(8000)
        cached["status"]["messages"].append(["execution_cached",{"nodes":["7"]}])
        result = summarize(dict(valid=job(2000), cached=cached, broken=None,
            error={"status":{"status_str":"error"}}, pending={"status":{"completed":False}}))
        self.assertEqual(result["reasons"],dict(cached=1, failed=1, incomplete=1, invalid=1))
        self.assertEqual(result["skipped"],4)
        self.assertEqual(result["total_seconds"],1)


def video(end=3000, model="private/path/model", width=1280, length=121):
    item = job(end)
    graph = {
        "1": {"class_type":"UNETLoader", "inputs":{"unet_name":model}},
        "2": {"class_type":"EmptyLTXVLatentVideo",
              "inputs":{"width":width, "height":704, "length":length}},
        "3": {"class_type":"KSampler",
              "inputs":{"model":["1",0],"latent_image":["2",0],"text":"hidden prompt"}},
        "4": {"class_type":"SaveVideo","inputs":{"video":["3",0]}},
        "5": {"class_type":"SaveImage","inputs":{}},
        "6": {"class_type":"UNETLoader","inputs":{"unet_name":"unrelated"}}
    }
    return dict(item, prompt=[0,"id",graph], outputs={"4":{}})


class VideoReport(unittest.TestCase):
    def report(self, *items):
        from history import video_report
        return video_report(dict(enumerate(items)))

    @unittest.skipUnless(shutil.which("node"), "Node is required for the UI fixture")
    def test_cut_resolution_comparison(self):
        cached = video(length=77)
        cached["status"]["messages"].append(["execution_cached", {"nodes": ["3"]}])
        report = self.report(video(), video(5001), video(model="other", length=81),
                             video(width=960, length=55), cached)
        check = Path(__file__).resolve().parents[1] / "check.cjs"
        result = subprocess.check_output(
            ["node", str(check), "--compare-json"], input=json.dumps(report).encode(),
            timeout=20).decode("utf-8")
        self.assertIn("같은 해상도 3 / 4그룹", result)
        self.assertIn("M1 · 121프레임 · 성공 2건 · 중앙값 3.0005초 · 실패 0건 · 캐시 0건", result)
        self.assertIn("M2 · 81프레임 · 성공 1건 · 중앙값 2초 · 실패 0건 · 캐시 0건", result)
        self.assertIn("M1 · 77프레임 · 성공 0건 · 중앙값 없음 · 실패 0건 · 캐시 1건", result)
        for excluded in ("55프레임", "private", "hidden prompt"):
            self.assertNotIn(excluded, result)

    def test_groups_and_privacy(self):
        result = self.report(video(), video(5000), video(model="other"),
                             video(width=960), video(length=81))
        self.assertEqual(len(result["groups"]), 4)
        row = result["groups"][0]
        self.assertEqual((row["count"],row["median_seconds"]), (2,3))
        self.assertNotIn("private", str(result))
        self.assertNotIn("hidden prompt", str(result))
        self.assertEqual(result["groups"][1]["model"], "M2")

    def test_wan22_5b_template(self):
        item = video()
        item["prompt"][2]["2"]["class_type"] = "Wan22ImageToVideoLatent"
        row = self.report(item)["groups"][0]
        self.assertEqual((row["width"], row["height"], row["frames"], row["count"]), (1280, 704, 121, 1))

    def test_mixed(self):
        image = video()
        image["outputs"] = {"5":{}}
        failed = video()
        failed["status"]["status_str"] = "error"
        cached = video()
        cached["status"]["messages"].append(["execution_cached",{"nodes":["3"]}])
        result = self.report(video(), image, job(3000), failed, cached, video(width=False))
        self.assertEqual(result["excluded"], dict(image=1,unknown=2,failed=1,
                                                 cached=1,incomplete=0,invalid=0))
        self.assertEqual(result["groups"], [dict(width=1280, height=704, frames=121, model="M1",
                         count=1, median_seconds=2, failed=1, cached=1)])

    def test_failure_uses_requested_outputs(self):
        def failed(targets, outputs, **options):
            item = video(**options)
            item["status"]["status_str"] = "error"
            item["prompt"] += [{}, targets]
            item["outputs"] = outputs
            return item
        result = self.report(failed(["4"], {}), failed(["5", "4"], {"5": {}}),
                             failed(["5"], {"5": {}}), failed(["4"], {}, length=81), video())
        self.assertEqual([(g["frames"], g["count"], g["median_seconds"], g["failed"], g["cached"])
                          for g in result["groups"]], [(121, 1, 2, 2, 0), (81, 0, None, 1, 0)])
        self.assertEqual(result["excluded"]["failed"], 4)
        self.assertNotIn("private", str(result))

    def test_failure_without_known_shape_stays_in_totals(self):
        item = video()
        item["status"]["status_str"] = "error"
        item["outputs"] = {}
        broken = {"status": {"status_str": "error"}}
        result = self.report(item, broken)
        self.assertEqual((result["groups"], result["excluded"]["failed"]), ([], 2))

    def test_ambiguous_graph(self):
        item = video()
        item["prompt"][2]["3"]["inputs"].update(loop=["3",0], second=["6",0])
        self.assertEqual(self.report(item)["excluded"]["unknown"], 1)
