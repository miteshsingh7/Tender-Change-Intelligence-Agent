"""One local reviewer workspace. Set DATABASE_URL to a PostgreSQL DSN to share it."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@contextmanager
def session():
    dsn = os.getenv("DATABASE_URL")
    if dsn:
        import psycopg
        conn = psycopg.connect(dsn)
    else:
        conn = sqlite3.connect(os.getenv("TENDER_DB", ROOT / "review.sqlite3"), timeout=10)
    try:
        with conn:
            def run(sql, args=()):
                return conn.execute(sql.replace("?", "%s") if dsn else sql, args)
            yield run
    finally:
        conn.close()


def setup():
    with session() as run:
        run("CREATE TABLE IF NOT EXISTS checks(id INTEGER PRIMARY KEY,stamp TEXT,message TEXT)")
        run("CREATE TABLE IF NOT EXISTS watch(tid TEXT PRIMARY KEY)")
        run("CREATE TABLE IF NOT EXISTS imports(revision TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        run("""CREATE TABLE IF NOT EXISTS decisions(
            event TEXT PRIMARY KEY, status TEXT NOT NULL, note TEXT NOT NULL, updated TEXT NOT NULL)""")


def state():
    with session() as run:
        watched = {r[0] for r in run("SELECT tid FROM watch")}
        reviews = {k: (s, n, d) for k, s, n, d in run("SELECT * FROM decisions")}
        uploads = [json.loads(row[0]) for row in run("SELECT payload FROM imports ORDER BY revision")]
    return watched, reviews, uploads


def watch(tid, enabled):
    with session() as run:
        run("INSERT INTO watch VALUES (?) ON CONFLICT(tid) DO NOTHING" if enabled
            else "DELETE FROM watch WHERE tid=?", (tid,))


def save_pair(pair):
    with session() as run:
        run("INSERT INTO imports VALUES (?,?) ON CONFLICT(revision) DO NOTHING",
            (pair["revision"], json.dumps(pair)))


def decide(event, status, note):
    if status not in {"Confirmed", "Dismissed", "Pending"}:
        raise ValueError("Invalid review status")
    with session() as run:
        run("""INSERT INTO decisions VALUES (?,?,?,?) ON CONFLICT(event) DO UPDATE SET
             status=excluded.status, note=excluded.note, updated=excluded.updated""",
            (event, status, note, datetime.now(timezone.utc).isoformat(timespec="seconds")))
