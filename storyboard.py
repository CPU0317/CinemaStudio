"""Build an offline shot timeline from a manually authored script."""
import argparse
import json
import re
from pathlib import Path

DEFAULT = Path("output/story.json")


def template():
    return {
        "title": "",
        "sources": {"S1": {"origin": "", "rights": "pending", "evidence": ""}},
        "characters": {"C1": {"name": "", "appearance": "", "sources": ["S1"]}},
        "shots": [{"id": "A01", "duration_ms": 5000, "visual": "", "script": "",
                   "cast": ["C1"], "sources": ["S1"]}],
    }


class InvalidField(ValueError):
    pass


def require(condition, field):
    if not condition:
        raise InvalidField(field)


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def references(row, field, catalog):
    refs = row.get(field)
    require(isinstance(refs, list) and (refs or field == "cast"), field)
    require(all(filled(ref) and ref in catalog for ref in refs), field)
    require(len(set(refs)) == len(refs), field)
    return refs


def build(project):
    require(isinstance(project, dict) and filled(project.get("title")), "title")
    sources, people, shots = (project.get(k) for k in ("sources", "characters", "shots"))
    require(isinstance(sources, dict) and sources, "sources")
    require(isinstance(people, dict), "characters")
    require(isinstance(shots, list) and shots, "shots")
    pending = set()
    for key, src in sources.items():
        require(filled(key) and isinstance(src, dict) and filled(src.get("origin")), "origin")
        require(src.get("rights") in ("original", "licensed", "pending"), "rights")
        if src["rights"] == "pending" or not filled(src.get("evidence")):
            pending.add(key)
    for key, person in people.items():
        require(filled(key) and isinstance(person, dict), "characters")
        require(filled(person.get("name")) and filled(person.get("appearance")), "appearance")
        references(person, "sources", sources)
        if "reference_sha256" in person:
            digest = person["reference_sha256"]
            require(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest),
                    "reference_sha256")

    timeline, blocked, seen = [], [], set()
    start = 0
    for shot in shots:
        require(isinstance(shot, dict), "shots")
        code, duration = shot.get("id"), shot.get("duration_ms")
        require(filled(code) and code not in seen, "id")
        seen.add(code)
        require(type(duration) is int and duration > 0, "duration_ms")
        require(filled(shot.get("visual")), "visual")
        require(isinstance(shot.get("script"), str), "script")
        cast = references(shot, "cast", people)
        used = set(references(shot, "sources", sources))
        for actor in cast:
            used.update(people[actor]["sources"])
        unresolved = sorted(used & pending)
        if unresolved:
            blocked.append(code)
        timeline.append(dict(id=code, start_ms=start, end_ms=start + duration,
                             visual=shot["visual"], script=shot["script"], cast=cast,
                             sources=sorted(used), pending_sources=unresolved))
        start += duration
    return dict(title=project["title"], duration_ms=start, blocked_shots=blocked,
                timeline=timeline)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate key")
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=Path, default=DEFAULT)
    parser.add_argument("--init", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.init:
            args.file.parent.mkdir(parents=True, exist_ok=True)
            with args.file.open("x", encoding="utf-8") as stream:
                json.dump(template(), stream, indent=2)
            return 0
        raw = args.file.read_text(encoding="utf-8-sig")
        board = build(json.loads(raw, object_pairs_hook=unique))
        print(json.dumps(board, indent=2))
        return 2 if board["blocked_shots"] else 0
    except FileExistsError:
        parser.exit(1, "기존 파일을 보존했습니다. 다른 경로를 지정하세요.\n")
    except InvalidField as error:
        parser.exit(1, f"콘티 항목 {error}을 확인하세요.\n")
    except (OSError, ValueError, RecursionError):
        parser.exit(1, "콘티 파일과 필수 항목, 중복 키 및 참조 ID를 확인하세요.\n")


if __name__ == "__main__":
    raise SystemExit(main())
