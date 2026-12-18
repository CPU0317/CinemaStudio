"""Track already submitted local ComfyUI jobs separately from rehearsals."""
import argparse
from collections import Counter
from contextlib import closing
import hashlib
import http.client
import json
from pathlib import Path
import sqlite3
import time

from history import job_history, local_job, local_queue, validate_job_id
from preflight import local_file
from storyboard import DEFAULT, build, unique

OUTPUT = Path(__file__).resolve().parent / "output"


def project_revision(project):
    encoded = json.dumps(project, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def check_all(project, folder=OUTPUT):
    shots = [row["id"] for row in build(project)["timeline"]]
    revision = project_revision(project)
    attempts = {hashlib.sha256(shot.encode()).hexdigest(): [] for shot in shots}
    path = folder / "shot_jobs.sqlite3"
    try:
        path.stat()
    except FileNotFoundError:
        pass
    else:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            for key, number, job in db.execute(
                    "SELECT shot,attempt,job FROM attempts WHERE revision=? ORDER BY attempt",
                    (revision,)):
                if (key not in attempts or type(number) is not int or number < 1
                        or not isinstance(job, str)):
                    raise ValueError("Invalid registration")
                validate_job_id(job)
                attempts[key].append((number, job))

    errors = (ValueError, OSError, RecursionError, http.client.HTTPException)
    active = {}
    if any(attempts.values()):
        try:
            active = local_queue()
        except errors:
            active = None
    deadline = time.monotonic() + 30
    rows, missing = [], []
    for shot in shots:
        entries = attempts[hashlib.sha256(shot.encode()).hexdigest()]
        if not entries:
            missing.append(shot)
        for number, job in entries:
            if active is None:
                state = "unavailable"
            elif job in active:
                state = active[job]
            elif time.monotonic() >= deadline:
                state = "unchecked"
            else:
                try:
                    state = job_history(job)
                except errors:
                    state = "unavailable"
            rows.append(dict(shot=shot, attempt=number, state=state))
    return dict(revision=revision, shots=len(shots), unregistered=missing, attempts=rows,
                counts=dict(Counter(row["state"] for row in rows)))


def track(project, shot, attempt, job=None, folder=OUTPUT):
    board = build(project)
    if shot not in {row["id"] for row in board["timeline"]}:
        raise ValueError("Unknown shot")
    if type(attempt) is not int or not 1 <= attempt < 2**63:
        raise ValueError("Invalid attempt")
    revision = project_revision(project)
    key = (revision, hashlib.sha256(shot.encode()).hexdigest(), attempt)
    path = folder / "shot_jobs.sqlite3"
    if job is not None:
        validate_job_id(job)
        folder.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS attempts (
                revision TEXT NOT NULL, shot TEXT NOT NULL, attempt INTEGER NOT NULL,
                job TEXT NOT NULL UNIQUE, PRIMARY KEY(revision, shot, attempt))""")
            db.execute("""INSERT INTO attempts VALUES (?,?,?,?)
                ON CONFLICT(revision, shot, attempt) DO NOTHING""", (*key, job))
            if db.execute("SELECT job FROM attempts WHERE revision=? AND shot=? AND attempt=?",
                          key).fetchone() != (job,):
                raise ValueError("Conflicting registration")
        state = "registered"
    else:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT job FROM attempts WHERE revision=? AND shot=? AND attempt=?",
                             key).fetchone()
        if row is None or not isinstance(row[0], str):
            raise ValueError("No matching job")
        # Never hold a database transaction during the loopback request.
        state = local_job(row[0])
    return dict(shot=shot, attempt=attempt, state=state)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("register", "check", "check-all"))
    parser.add_argument("--file", type=Path, default=DEFAULT)
    parser.add_argument("--shot")
    parser.add_argument("--attempt", type=int)
    parser.add_argument("--job")
    args = parser.parse_args(argv)
    if args.action == "check-all":
        if args.shot is not None or args.attempt is not None:
            parser.error("check-all covers every shot and attempt")
    elif args.shot is None or args.attempt is None:
        parser.error("--shot and --attempt are required")
    if (args.action == "register") != (args.job is not None):
        parser.error("register requires --job and check uses the saved ID")
    try:
        raw = local_file(args.file).read_text(encoding="utf-8-sig")
        project = json.loads(raw, object_pairs_hook=unique)
        if args.action == "check-all":
            result = check_all(project)
            print(json.dumps(result))
            if {"unchecked", "unavailable"} & result["counts"].keys():
                parser.exit(2)
            return
        print(json.dumps(track(project, args.shot, args.attempt, args.job)))
    except (ValueError, OSError, RecursionError, sqlite3.Error, http.client.HTTPException):
        parser.exit(1, "콘티, 장면, 시도 번호, 작업 등록 내역과 로컬 연결을 확인하세요.\n")


if __name__ == "__main__":
    main()
