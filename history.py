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
            if not 0 < ms < 2**63:
                raise ValueError
            times.append(ms / 1000)
        except (TypeError, ValueError, AttributeError, KeyError):
            rejected["invalid"] += 1
    return dict(count=len(times), skipped=sum(rejected.values()), reasons=rejected,
                median_seconds=median(times) if times else None,
                total_seconds=round(sum(times), 3))

VIDEO_OUTPUTS = {"SaveVideo", "VHS_VideoCombine", "SaveWEBM"}
VIDEO_SHAPES = {"EmptyLTXVLatentVideo", "EmptyHunyuanLatentVideo",
                "WanImageToVideo", "LTXVImgToVideo", "EmptyMochiLatentVideo"}


def classify(entry):
    """Only follow graph edges feeding the executed video output."""
    try:
        graph = entry["prompt"][2]
        outputs = [graph[str(k)]["class_type"] for k in entry["outputs"]]
        roots = [str(k) for k in entry["outputs"]
                 if graph[str(k)]["class_type"] in VIDEO_OUTPUTS]
        if not roots:
            return "image" if "SaveImage" in outputs else "unknown"
        if len(roots) != 1:
            return "unknown"
        seen, shapes, models = set(), set(), set()
        while roots:
            key = roots.pop()
            if key in seen:
                continue
            seen.add(key)
            node = graph[key]
            kind, args = node["class_type"], node["inputs"]
            if kind in VIDEO_SHAPES:
                size = (args["width"], args["height"], args["length"])
                if any(type(v) is not int or v <= 0 for v in size):
                    return "unknown"
                shapes.add(size)
            if kind in ("UNETLoader", "CheckpointLoaderSimple"):
                model = args["unet_name" if kind == "UNETLoader" else "ckpt_name"]
                if not isinstance(model, str) or not model.strip():
                    return "unknown"
                models.add(model)
            for ref in args.values():
                if (isinstance(ref, list) and len(ref) == 2 and
                        isinstance(ref[0], str) and type(ref[1]) is int):
                    roots.append(ref[0])
        if len(shapes) == len(models) == 1:
            return (*shapes.pop(), models.pop())
    except (KeyError, IndexError, TypeError, AttributeError):
        pass
    return "unknown"


def video_report(data):
    """Return per-export model aliases only. Never return raw history fields."""
    if not isinstance(data, dict):
        raise ValueError("Expected a ComfyUI history object")
    groups, aliases = {}, {}
    excluded = dict(image=0, unknown=0, cached=0, failed=0, incomplete=0, invalid=0)
    for entry in data.values():
        sample = summarize({"entry": entry})
        if not sample["count"]:
            for name, count in sample["reasons"].items():
                excluded[name] += count
            continue
        key = classify(entry)
        if isinstance(key, str):
            excluded[key] += 1
            continue
        groups.setdefault(key, []).append(sample["total_seconds"])
    rows = []
    for (width, height, frames, model), times in groups.items():
        alias = aliases.setdefault(model, f"M{len(aliases)+1}")
        rows.append(dict(width=width, height=height, frames=frames, model=alias,
                         count=len(times), median_seconds=median(times)))
    return dict(groups=rows, excluded=excluded)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--videos", action="store_true", help="Group supported video runs only")
    args = parser.parse_args()
    analyze = video_report if args.videos else summarize
    print(json.dumps(analyze(json.loads(args.file.read_text(encoding="utf-8-sig")))))
