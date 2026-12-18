"""Sample local device usage during an existing ComfyUI job. Never submit work."""
import argparse
from datetime import datetime, timezone
import http.client
import json
from pathlib import Path
import time
import uuid

from history import job_history, local_memory, local_queue, validate_job_id
from quality import CUES

OUTPUT = Path(__file__).resolve().parent / "output" / "memory"


def alone(queue, job):
    return queue.get(job) == "running" and list(queue.values()).count("running") == 1


def sample(result, before, job):
    memory = local_memory() if alone(before, job) else None
    if memory is None or not alone(local_queue(), job):
        result["discarded"] += 1
        return
    result["samples"] += 1
    for key in ("vram", "ram"):
        counter = memory[key]
        if counter is not None:
            if key == "ram":
                result["ram_samples"] += 1
            field = "peak_" + key + "_mib"
            result[field] = max(result[field] or 0, counter["used_mib"])


def observe(scene, attempt, job, seconds):
    validate_job_id(job)
    if scene not in CUES or type(attempt) is not int or not 1 <= attempt <= 999999:
        raise ValueError("Invalid scene or attempt")
    if type(seconds) is not int or not 1 <= seconds <= 86400:
        raise ValueError("Invalid time limit")
    start = time.monotonic()
    result = dict(scene=scene, attempt=attempt, started_utc=datetime.now(timezone.utc).isoformat(),
                  state="timeout", samples=0, discarded=0, ram_samples=0,
                  peak_vram_mib=None, peak_ram_mib=None)
    try:
        while time.monotonic() - start < seconds:
            before = local_queue()
            if job not in before:
                result["state"] = job_history(job)
                break
            if before[job] == "running":
                sample(result, before, job)
            time.sleep(max(0, min(2, seconds - (time.monotonic() - start))))
    except (OSError, http.client.HTTPException, RecursionError, ValueError):
        result["state"] = "unavailable"
    except KeyboardInterrupt:
        result["state"] = "stopped"
    result["observation_ms"] = int((time.monotonic() - start) * 1000)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", required=True, choices=CUES)
    parser.add_argument("--attempt", required=True, type=int)
    parser.add_argument("--job", required=True)
    parser.add_argument("--seconds", type=int, default=1800)
    args = parser.parse_args(argv)
    try:
        report = observe(args.scene, args.attempt, args.job, args.seconds)
    except ValueError:
        parser.error("장면, 시도 번호, 작업 UUID와 관측 제한 시간을 확인하세요.")
    body = json.dumps(report, indent=2)
    print(body)
    try:
        OUTPUT.mkdir(parents=True, exist_ok=True)
        name = f"{args.scene}-{args.attempt}-{uuid.uuid4().hex}.json"
        with (OUTPUT / name).open("x", encoding="utf-8") as stream:
            stream.write(body)
    except OSError:
        parser.exit(1, "관측 결과를 저장할 수 없습니다. 위 출력을 보관하세요.\n")
    if (report["state"] != "succeeded" or not report["samples"]
            or report["ram_samples"] != report["samples"] or report["discarded"]):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
