"""Summarize a local ComfyUI history export without exposing prompts or paths."""
import argparse
import json
from statistics import median
from pathlib import Path

def summarize(data):
    if not isinstance(data, dict):
        raise ValueError("Expected a ComfyUI history object")
    times = []
    rejected = dict(cached=0, failed=0, incomplete=0, invalid=0)
    for entry in data.values():
        try:
            status = entry["status"]
            if status.get("status_str") == "error":
                rejected["failed"] += 1
                continue
            if status.get("completed") is not True or status.get("status_str") != "success":
                rejected["incomplete"] += 1
                continue
            events = status["messages"]
            if any(k == "execution_cached" and v.get("nodes") for k, v in events):
                rejected["cached"] += 1
                continue
            def stamp(key):
                values = [v["timestamp"] for k, v in events if k == key]
                if len(values) != 1 or type(values[0]) is not int:
                    raise ValueError
                return values[0]
            ms = stamp("execution_success") - stamp("execution_start")
            if ms <= 0:
                raise ValueError
            times.append(ms / 1000)
        except (TypeError, ValueError, AttributeError, KeyError):
            rejected["invalid"] += 1
    return dict(count=len(times), skipped=sum(rejected.values()), reasons=rejected,
                median_seconds=median(times) if times else None,
                total_seconds=round(sum(times), 3))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(json.loads(args.file.read_text(encoding="utf-8-sig")))))
