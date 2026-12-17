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
