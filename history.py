"""Summarize a local ComfyUI history export without exposing prompts or paths."""
import argparse
import http.client
import json
import re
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
                "WanImageToVideo", "LTXVImgToVideo", "EmptyMochiLatentVideo",
                "Wan22ImageToVideoLatent"}


def classify(entry, requested=False):
    """Only follow graph edges feeding the video output.

    Failed or cached runs may lack executed outputs, so requested=True
    prefers the output nodes ComfyUI recorded when the job was queued.
    """
    try:
        graph = entry["prompt"][2]
        targets = entry["outputs"]
        if requested and len(entry["prompt"]) > 4:
            targets = entry["prompt"][4]
        outputs = [graph[str(k)]["class_type"] for k in targets]
        roots = [str(k) for k in targets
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

    def group(key):
        return groups.setdefault(key, dict(times=[], failed=0, cached=0))

    excluded = dict(image=0, unknown=0, cached=0, failed=0, incomplete=0, invalid=0)
    for entry in data.values():
        sample = summarize({"entry": entry})
        if not sample["count"]:
            reason = next(name for name, count in sample["reasons"].items() if count)
            excluded[reason] += 1
            if reason in ("failed", "cached"):
                key = classify(entry, requested=True)
                if not isinstance(key, str):
                    group(key)[reason] += 1
            continue
        key = classify(entry)
        if isinstance(key, str):
            excluded[key] += 1
            continue
        group(key)["times"].append(sample["total_seconds"])
    rows = []
    for (width, height, frames, model), runs in groups.items():
        times = runs["times"]
        alias = aliases.setdefault(model, f"M{len(aliases)+1}")
        rows.append(dict(width=width, height=height, frames=frames, model=alias,
                         count=len(times), median_seconds=median(times) if times else None,
                         failed=runs["failed"], cached=runs["cached"]))
    return dict(groups=rows, excluded=excluded)


MAX_HISTORY_BYTES = 8 * 1024 * 1024


def _local_json(path):
    """Read local ComfyUI JSON, without proxy or redirect support."""
    conn = http.client.HTTPConnection("127.0.0.1", 8188, timeout=5)
    try:
        conn.request("GET", path)
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError("Unexpected status")
            body = response.read(MAX_HISTORY_BYTES + 1)
            if len(body) > MAX_HISTORY_BYTES:
                raise ValueError("History too large")
            if response.length:
                raise ValueError("Incomplete history")
            return json.loads(body.decode("utf-8-sig"))
    finally:
        conn.close()


def local_memory():
    """Return only memory counters for ComfyUI's primary CUDA device and host."""
    data = _local_json("/system_stats")
    devices = data.get("devices") if isinstance(data, dict) else None
    if not isinstance(devices, list) or not devices or not isinstance(devices[0], dict):
        raise ValueError("Missing primary GPU")
    gpu = devices[0]
    if gpu.get("type") != "cuda":
        raise ValueError("Primary device is not CUDA")

    def counters(source, key):
        if not isinstance(source, dict):
            raise ValueError("Missing memory data")
        total, free = source.get(key + "_total"), source.get(key + "_free")
        if (type(total) is not int or type(free) is not int
                or not 0 <= free <= total or not 2**20 <= total < 2**63):
            raise ValueError("Invalid memory counters")
        return dict(total_mib=total // 2**20, free_mib=free // 2**20,
                    used_mib=(total - free + 2**20 - 1) // 2**20)

    result = {"vram": counters(gpu, "vram")}
    try:
        result["ram"] = counters(data.get("system"), "ram")
    except ValueError:
        result["ram"] = None
    return result


def local_history():
    return _local_json("/history?max_items=100")


def validate_job_id(job):
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", job):
        raise ValueError("Expected a canonical lowercase prompt UUID")


def local_job(job):
    """Read a snapshot only. Missing history never authorizes another submission."""
    validate_job_id(job)
    active = local_queue()
    if job in active:
        return active[job]
    return job_history(job)


def local_queue():
    queue = _local_json("/queue")
    if not isinstance(queue, dict):
        raise ValueError("Invalid queue")
    matches = {}
    for state in ("running", "pending"):
        rows = queue.get("queue_" + state)
        if not isinstance(rows, list):
            raise ValueError("Invalid queue")
        for row in rows:
            if not isinstance(row, list) or len(row) < 2 or not isinstance(row[1], str):
                raise ValueError("Invalid queue row")
            if row[1] in matches:
                raise ValueError("Ambiguous queue")
            matches[row[1]] = state
    return matches


def job_history(job):
    validate_job_id(job)
    data = _local_json("/history/" + job)
    if data == {}:
        return "unknown"
    if not isinstance(data, dict) or set(data) != {job} or not isinstance(data[job], dict):
        raise ValueError("Invalid job history")
    entry = data[job]
    prompt = entry.get("prompt")
    if "prompt" in entry and (not isinstance(prompt, list) or len(prompt) < 2 or prompt[1] != job):
        raise ValueError("Mismatched history")
    status = entry.get("status")
    if not isinstance(status, dict):
        raise ValueError("Invalid status")
    if status.get("completed") is True and status.get("status_str") == "success":
        return "succeeded"
    if status.get("completed") is False and status.get("status_str") == "error":
        return "failed"
    return "unknown"


def main(argv=None):
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("file", type=Path, nargs="?")
    source.add_argument("--local", action="store_true", help="Read local ComfyUI on port 8188")
    source.add_argument("--job", help="Check a local ComfyUI prompt UUID without resubmitting")
    parser.add_argument("--videos", action="store_true", help="Group supported video runs only")
    args = parser.parse_args(argv)
    if args.job is not None and args.videos:
        parser.error("--job and --videos cannot be combined")
    analyze = video_report if args.videos else summarize
    try:
        if args.job is not None:
            print(json.dumps({"state": local_job(args.job)}))
            return
        data = local_history() if args.local else json.loads(args.file.read_text(encoding="utf-8-sig"))
        report = analyze(data)
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        parser.exit(1, "이력을 읽을 수 없습니다. 파일 또는 로컬 ComfyUI 연결과 응답 형식을 확인하세요.\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
