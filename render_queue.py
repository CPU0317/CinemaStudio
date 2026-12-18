"""Local rehearsal of a single-worker queue. No rendering or network I/O."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import uuid

from preflight import local_file, preview
from storyboard import DEFAULT, unique

ACTIONS = ("status", "pause", "resume", "claim", "finish", "fail", "recover", "retry")


def validate_snapshot(jobs, size, paused):
    """Never claim or recover from inconsistent persisted state."""
    if paused not in (0, 1) or [row[0] for row in jobs] != list(range(size)):
        raise ValueError("incomplete queue")
    tokens = set()
    running = 0
    for _, state, count, key in jobs:
        if state not in ("waiting", "running", "done", "failed"):
            raise ValueError("unknown job state")
        if type(count) is not int or count < 0 or (state != "waiting" and not count):
            raise ValueError("invalid attempts")
        if state in ("running", "failed"):
            if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{32}", key) or key in tokens:
                raise ValueError("invalid attempt token")
            tokens.add(key)
        elif key is not None:
            raise ValueError("unexpected attempt token")
        running += state == "running"
    if running > 1:
        raise ValueError("multiple active jobs")


def update(project, images, action, token=None, folder=Path(__file__).resolve().parent / "output"):
    """Recheck inputs, then serialize state changes for this project revision."""
    report = preview(project, images)
    ready = {s["id"] for s in report["queue"]}
    ids = [shot["id"] for shot in project["shots"]]
    encoded = json.dumps(project, sort_keys=True, separators=(",", ":")).encode()
    revision = hashlib.sha256(encoded).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(folder / "rehearsal.sqlite3")) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS runs (revision TEXT PRIMARY KEY, paused INTEGER)")
        db.execute("""CREATE TABLE IF NOT EXISTS jobs (
            revision TEXT, position INTEGER, state TEXT, attempts INTEGER, token TEXT,
            PRIMARY KEY(revision, position))""")
        if db.execute("SELECT 1 FROM runs WHERE revision=?", (revision,)).fetchone() is None:
            if action not in ("status", "claim", "pause"):
                raise ValueError("unknown revision")
            db.execute("INSERT INTO runs VALUES (?,0)", (revision,))
            db.executemany("INSERT INTO jobs VALUES (?,?,'waiting',0,NULL)",
                           ((revision, i) for i in range(len(ids))))
        paused = db.execute("SELECT paused FROM runs WHERE revision=?", (revision,)).fetchone()[0]

        def rows():
            return db.execute("""SELECT position,state,attempts,token FROM jobs
                WHERE revision=? ORDER BY position""", (revision,)).fetchall()

        jobs = rows()
        validate_snapshot(jobs, len(ids), paused)
        lease = None
        if action in ("pause", "resume"):
            paused = int(action == "pause")
            db.execute("UPDATE runs SET paused=? WHERE revision=?", (paused, revision))
        elif action == "claim":
            if paused or any(j[1] == "running" for j in jobs):
                raise ValueError("paused or busy")
            for pos, state, _, _ in jobs:
                if state == "waiting" and ids[pos] in ready:
                    lease = uuid.uuid4().hex
                    db.execute("""UPDATE jobs SET state='running', attempts=attempts+1,
                        token=? WHERE revision=? AND position=?""", (lease, revision, pos))
                    break
        elif action in ("finish", "fail", "recover", "retry"):
            required = "failed" if action == "retry" else "running"
            match = next((pos for pos, state, _, key in jobs
                          if state == required and key == token and token), None)
            if match is None or (action == "finish" and ids[match] not in ready):
                raise ValueError("stale attempt or blocked shot")
            target = {"finish": "done", "fail": "failed"}.get(action, "waiting")
            db.execute("UPDATE jobs SET state=?,token=? WHERE revision=? AND position=?",
                       (target, token if target == "failed" else None, revision, match))
        elif action != "status":
            raise ValueError("unknown action")
        result = [dict(id=ids[pos], state=state, attempts=count, token=key)
                  for pos, state, count, key in rows()]
        return dict(simulation=True, revision=revision, paused=bool(paused),
                    claimed=lease, jobs=result, held=report["held"])


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=ACTIONS)
    parser.add_argument("--file", type=Path, default=DEFAULT)
    parser.add_argument("--image", nargs=2, action="append", default=[])
    parser.add_argument("--token")
    args = parser.parse_args(argv)
    try:
        images = {actor: local_file(Path(name)) for actor, name in args.image}
        if len(images) != len(args.image):
            raise ValueError("duplicate actor")
        raw = local_file(args.file).read_text(encoding="utf-8-sig")
        project = json.loads(raw, object_pairs_hook=unique)
        print(json.dumps(update(project, images, args.action, args.token), indent=2))
    except (ValueError, OSError, RecursionError, sqlite3.Error):
        parser.exit(1, "콘티, 이미지, 대기열 상태와 시도 토큰을 확인하세요.\n")


if __name__ == "__main__":
    main()
