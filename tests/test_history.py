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
        self.assertIn("같은 해상도 2 / 3그룹", result)
        self.assertIn("M1 · 121프레임 · 성공 2건 · 중앙값 3.0005초", result)
        self.assertIn("M2 · 81프레임 · 성공 1건 · 중앙값 2초", result)
        for excluded in ("77프레임", "55프레임", "private", "hidden prompt"):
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
        self.assertEqual(result["groups"][0]["count"], 1)

    def test_ambiguous_graph(self):
        item = video()
        item["prompt"][2]["3"]["inputs"].update(loop=["3",0], second=["6",0])
        self.assertEqual(self.report(item)["excluded"]["unknown"], 1)
