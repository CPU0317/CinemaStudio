"""Preview a local queue without running a model or reading paths from the project."""
import argparse
import hashlib
import http.client
import json
from pathlib import Path

from storyboard import DEFAULT, build, unique

MAX_IMAGE = 16 * 1024 * 1024


def local_file(path):
    # Reject UNC and device paths before any filesystem access.
    if str(path).replace("\\", "/").startswith("//"):
        raise ValueError("local file required")
    return path


def check_image(path, expected):
    if not expected:
        return "unregistered"
    if path is None:
        return "missing"
    try:
        if not local_file(path).is_file():
            return "missing"
        with path.open("rb") as stream:
            data = stream.read(MAX_IMAGE + 1)
    except (ValueError, OSError):
        return "unreadable"
    if len(data) > MAX_IMAGE:
        return "oversize"
    if not (data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")) or
            (data.startswith(b"RIFF") and data[8:12] == b"WEBP")):
        return "format"
    if hashlib.sha256(data).hexdigest() != expected:
        return "mismatch"
    return "matched"


def preview(project, images):
    board = build(project)
    cast = {actor for shot in board["timeline"] for actor in shot["cast"]}
    if not images.keys() <= cast:
        raise ValueError("unknown or unused actor")
    checks = {actor: check_image(images.get(actor),
                                 project["characters"][actor].get("reference_sha256"))
              for actor in sorted(cast)}
    queue, held = [], []
    for shot in board["timeline"]:
        issues = {actor: checks[actor] for actor in shot["cast"]
                  if checks[actor] != "matched"}
        if issues or shot["pending_sources"]:
            held.append(dict(id=shot["id"], images=issues,
                             pending_sources=shot["pending_sources"]))
        else:
            queue.append(dict(id=shot["id"], start_ms=shot["start_ms"],
                              end_ms=shot["end_ms"]))
    return dict(preview_only=True, queue=queue, held=held)


def check_memory(report, vram_mib, ram_mib=None):
    """Apply optional free-memory thresholds without changing existing holds."""
    from history import local_memory

    limits = {"vram": vram_mib}
    if ram_mib is not None:
        limits["ram"] = ram_mib
    if any(type(n) is not int or not 0 < n < 2**43 for n in limits.values()):
        raise ValueError("Expected positive MiB thresholds")
    try:
        snapshot = local_memory()
    except (OSError, ValueError, RecursionError, http.client.HTTPException):
        snapshot = {"vram": None, "ram": None}
    reasons = []
    for key, minimum in limits.items():
        if snapshot[key] is None:
            reasons.append(key + "_unavailable")
        elif snapshot[key]["free_mib"] < minimum:
            reasons.append(key + "_low")
    memory = dict(snapshot, minimum_free_mib=limits, reasons=reasons)
    if not reasons:
        return dict(report, memory=memory)
    blocked = [dict(id=row["id"], images={}, pending_sources=[], memory=reasons)
               for row in report["queue"]]
    return dict(report, memory=memory, queue=[], held=report["held"] + blocked)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=Path, default=DEFAULT)
    parser.add_argument("--image", nargs=2, action="append", default=[],
                        metavar=("ACTOR_ID", "LOCAL_FILE"))
    parser.add_argument("--min-free-vram-mib", type=int, help="Query local ComfyUI before preview")
    parser.add_argument("--min-free-ram-mib", type=int, help="Also require free host memory")
    args = parser.parse_args(argv)
    if args.min_free_ram_mib is not None and args.min_free_vram_mib is None:
        parser.error("--min-free-ram-mib requires --min-free-vram-mib")
    try:
        images = {}
        for actor, filename in args.image:
            if actor in images:
                raise ValueError("duplicate actor")
            images[actor] = local_file(Path(filename))
        raw = local_file(args.file).read_text(encoding="utf-8-sig")
        report = preview(json.loads(raw, object_pairs_hook=unique), images)
        if args.min_free_vram_mib is not None:
            report = check_memory(report, args.min_free_vram_mib, args.min_free_ram_mib)
        print(json.dumps(report, indent=2))
        return 2 if report["held"] else 0
    except (OSError, ValueError, RecursionError):
        parser.exit(1, "콘티와 로컬 파일 경로, 등장인물 ID 및 메모리 기준(양의 정수 MiB)을 확인하세요.\n")


if __name__ == "__main__":
    raise SystemExit(main())
