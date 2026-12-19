"""Offline, manually entered production measurements, separate from quality review."""
import argparse
import json
import re
from pathlib import Path

from quality import CUES

LOG = Path("output/six-cuts.json")
FIELDS = ("elapsed_ms", "peak_vram_mib", "peak_ram_mib", "outcome", "consistency")


def template(source):
    return {"source": source, "scenes": {
        scene: [dict.fromkeys(FIELDS)] for scene in CUES}}


def unique_keys(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate key")
    return record


def summarize(data):
    if not isinstance(data, dict) or data.get("source") not in ("simulation", "manual"):
        raise ValueError("source")
    if "settings" in data:
        settings = data["settings"]
        if (not isinstance(settings, dict)
                or settings.keys() - {"frames"} != {"model", "width", "height", "seconds"}
                or not isinstance(settings["model"], str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", settings["model"])):
            raise ValueError("settings")
        if "frames" in settings:
            frames = settings["frames"]
            if type(frames) is not int or not 1 <= frames <= 2**53 - 1:
                raise ValueError("settings")
        for field in ("width", "height", "seconds"):
            value = settings[field]
            limit = 60 if field == "seconds" else 16384
            if type(value) is not int or not 1 <= value <= limit:
                raise ValueError("settings")
    scenes = data.get("scenes")
    if not isinstance(scenes, dict) or scenes.keys() != CUES.keys():
        raise ValueError("scenes")
    rows = {}
    for scene in CUES:
        attempts = scenes[scene]
        if not isinstance(attempts, list):
            raise ValueError(scene)
        row = dict(attempts=0, kept=0, failed=0, inconsistent=0,
                   elapsed_ms=0, peak_vram_mib=None, peak_ram_mib=None)
        for item in attempts:
            if not isinstance(item, dict) or set(item) != set(FIELDS):
                raise ValueError(scene)
            if all(value is None for value in item.values()):
                continue
            if any(type(item[k]) is not int or item[k] <= 0 for k in FIELDS[:3]):
                raise ValueError(scene)
            outcome, consistency = item["outcome"], item["consistency"]
            if outcome not in ("kept", "rejected", "failed"):
                raise ValueError(scene)
            if outcome == "failed":
                if consistency is not None:
                    raise ValueError(scene)
                row["failed"] += 1
            elif type(consistency) is not bool or (outcome == "kept" and not consistency):
                raise ValueError(scene)
            row["inconsistent"] += consistency is False
            row["attempts"] += 1
            row["kept"] += outcome == "kept"
            row["elapsed_ms"] += item["elapsed_ms"]
            for key in ("peak_vram_mib", "peak_ram_mib"):
                row[key] = max(row[key] or 0, item[key])
        row["keep_rate"] = row["kept"] / row["attempts"] if row["attempts"] else None
        rows[scene] = row

    total = {k: sum(r[k] for r in rows.values())
             for k in ("attempts", "kept", "failed", "inconsistent", "elapsed_ms")}
    for key in ("peak_vram_mib", "peak_ram_mib"):
        total[key] = max((r[key] for r in rows.values() if r[key]), default=None)
    total["keep_rate"] = total["kept"] / total["attempts"] if total["attempts"] else None
    missing = [scene for scene in CUES if not rows[scene]["kept"]]
    total["ms_per_kept"] = total["elapsed_ms"] / total["kept"] if not missing else None
    report = dict(source=data["source"], missing_kept=missing, scenes=rows, total=total)
    if "settings" in data:
        report["settings"] = data["settings"].copy()
    return report


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--init", choices=("simulation", "manual"))
    parser.add_argument("--file", type=Path, default=LOG)
    args = parser.parse_args(argv)
    try:
        if args.init:
            args.file.parent.mkdir(parents=True, exist_ok=True)
            with args.file.open("x", encoding="utf-8") as out:
                json.dump(template(args.init), out, indent=2)
            return
        report = summarize(json.loads(args.file.read_text(encoding="utf-8-sig"),
                                      object_pairs_hook=unique_keys))
        print(json.dumps(report, indent=2))
    except FileExistsError:
        parser.exit(1, "기존 기록을 보존했습니다. --file로 새 경로를 지정하세요.\n")
    except (OSError, ValueError, OverflowError, RecursionError):
        parser.exit(1, "기록 파일 경로와 장면별 입력값을 확인하세요.\n")


if __name__ == "__main__":
    main()
