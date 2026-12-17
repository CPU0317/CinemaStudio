"""Local review of a matched one-minute test reel. No media leaves this PC."""
import argparse
import hashlib
import json
import subprocess
from fractions import Fraction
from pathlib import Path

REFERENCE = "d91214b9b37b90f5e60fe59eadbb2edd8fef14d85377f75b85a1dae9bfd894e4"
CUES = {"harbor": 7, "forest": 14, "portrait": 18, "lake": 22,
        "ripples": 26, "dawn": 52}
AUDIO = ("voice", "subtitle_sync", "music_balance")


def probe(path):
    cmd = ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
           "-f", "mov", "-show_streams", "-of", "json", str(path.resolve())]
    return json.loads(subprocess.check_output(cmd, timeout=60))["streams"]


def technical(streams):
    video = next((s for s in streams if s.get("codec_type") == "video"
                  and not s.get("disposition", {}).get("attached_pic")), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    issues = []
    if video.get("width", 0) < 1920 or video.get("height", 0) < 1080:
        issues.append("resolution")
    try:
        if Fraction(video["avg_frame_rate"]) < 24:
            issues.append("fps")
    except (KeyError, ValueError, TypeError, ZeroDivisionError):
        issues.append("fps")
    for name, stream in (("video", video), ("audio", audio)):
        try:
            if abs(Fraction(stream["duration"]) - 60) <= Fraction(1, 20):
                continue
        except (KeyError, ValueError, TypeError, ZeroDivisionError):
            pass
        issues.append(name + "_duration")
    return issues


def review(issues, scores):
    required = [*CUES, *AUDIO]
    if not isinstance(scores, dict):
        raise ValueError("Expected a JSON object")
    if issues or any(scores.get(key) == "worse" for key in required):
        return "REVISE"
    if all(scores.get(key) in ("equal", "better") for key in required):
        return "REVIEWED_PASS"
    return "PENDING_REVIEW"


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--ratings", type=Path)
    args = parser.parse_args()
    if digest(args.reference) != REFERENCE:
        parser.error("Reference differs from the approved original")
    fingerprint = digest(args.candidate)
    if fingerprint == REFERENCE:
        parser.error("Candidate must not be the reference")
    issues = technical(probe(args.candidate))
    form = dict(candidate_sha256=fingerprint,
                ratings=dict.fromkeys([*CUES, *AUDIO], "pending"))
    if args.ratings:
        form = json.loads(args.ratings.read_text(encoding="utf-8-sig"))
        if form.get("candidate_sha256") != fingerprint:
            parser.error("Ratings belong to a different candidate")
    result = review(issues, form["ratings"])
    print(json.dumps(dict(form, technical_issues=issues, status=result), indent=2))
    return 0 if result == "REVIEWED_PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
