"""Local request and answer history shared by Omarchy's input and answer tools."""
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from contextlib import contextmanager

STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "omarchy/voice-navigation"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
ASSISTANT_DIR = STATE / "assistant"
SEARCH_RESULT_PREFIX = "Opened search results for "


@contextmanager
def connect():
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = STATE / "history.sqlite3"
    descriptor = os.open(path, os.O_CREAT | os.O_WRONLY, 0o600)
    os.close(descriptor)
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY,
                requested_at REAL NOT NULL,
                source TEXT NOT NULL,
                request TEXT NOT NULL,
                status TEXT NOT NULL,
                detail TEXT,
                answer TEXT,
                agent TEXT,
                session_id TEXT,
                account TEXT
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS request_parents (
                request_id INTEGER PRIMARY KEY,
                previous_id INTEGER NOT NULL
            )""")
            db.execute("CREATE TABLE IF NOT EXISTS history_metadata (key TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE IF NOT EXISTS navigation_names (heard TEXT PRIMARY KEY, target TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS search_results (request_id INTEGER PRIMARY KEY, url TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS learned_choices (phrase TEXT PRIMARY KEY, choice TEXT NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS improvement_ideas (
                id INTEGER PRIMARY KEY, note TEXT NOT NULL, created_at REAL NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0
            )""")
            # Questions and chats run as T3 threads; older rows keep a CLI session instead.
            if "thread" not in {row[1] for row in db.execute("PRAGMA table_info(requests)")}:
                db.execute("ALTER TABLE requests ADD COLUMN thread TEXT")
            yield db
    finally:
        db.close()


def add(request, source):
    with connect() as db:
        return db.execute(
            "INSERT INTO requests(requested_at, source, request, status) VALUES(?, ?, ?, 'Running')",
            (time.time(), source, request),
        ).lastrowid


def finish(request_id, status, detail=None, *, answer=None, agent=None, session_id=None, account=None, url=None,
           thread=None):
    with connect() as db:
        db.execute(
            "UPDATE requests SET status=?, detail=?, answer=?, agent=?, session_id=?, account=?, thread=? WHERE id=?",
            (status, detail, answer, agent, session_id, account, thread, request_id),
        )
        if url is not None:
            db.execute("INSERT OR REPLACE INTO search_results (request_id, url) VALUES (?, ?)", (request_id, url))


def remove(request_ids):
    removing = set(request_ids)
    if not removing:
        return
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        removing &= {row["id"] for row in db.execute("SELECT id FROM requests WHERE status NOT IN ('Running','Removed')")}
        links = dict(db.execute("SELECT request_id,previous_id FROM request_parents ORDER BY request_id"))
        replacement = {}
        for child, parent in links.items():
            if child in removing or parent not in removing:
                continue
            deleted_root = parent
            while parent in removing:
                deleted_root = parent
                parent = links.get(parent)
            if parent is None:
                # When the root is removed, the first remaining follow-up
                # becomes the anchor for the other surviving branches.
                parent = replacement.setdefault(deleted_root, child)
            if parent == child:
                db.execute("DELETE FROM request_parents WHERE request_id=?", (child,))
            else:
                db.execute("UPDATE request_parents SET previous_id=? WHERE request_id=?", (parent, child))
        ids = [(request_id,) for request_id in removing]
        db.executemany("DELETE FROM request_parents WHERE request_id=?", ids)
        db.executemany("DELETE FROM search_results WHERE request_id=?", ids)
        # Keep only the reserved ID so old notifications cannot open later requests.
        db.executemany(
            """UPDATE requests SET requested_at=0, request='', source='', status='Removed',
               detail=NULL, answer=NULL, agent=NULL, session_id=NULL, account=NULL, thread=NULL
               WHERE id=? AND status<>'Running'""",
            ids,
        )


def remember_name(heard, target):
    with connect() as db:
        db.execute("""INSERT INTO navigation_names (heard, target) VALUES (?, ?)
                      ON CONFLICT(heard) DO UPDATE SET target=excluded.target""", (heard, target))


def corrected_name(heard):
    with connect() as db:
        row = db.execute("SELECT target FROM navigation_names WHERE heard=?", (heard,)).fetchone()
        return row["target"] if row else heard


def completed_search(row):
    return row["status"] == "Completed" and (row["detail"] or "").startswith(SEARCH_RESULT_PREFIX)


def routine_completion(row):
    """Recognize desktop actions saved before routine completions stopped being recorded."""
    if row["status"] != "Completed" or row["answer"]:
        return False
    detail = row["detail"] or ""
    if completed_search(row):
        return False
    if detail in {"Opening Codex", "Opening Claude Code"}:
        return bool(re.search(
            r"\b(?:ask[\s,:]+|talk to\s+)(?:code[\s-]*x|claude(?:\s+code)?)[\s.!?]*$",
            row["request"], re.I,
        ))
    return detail.startswith(("Opened ", "Switched ", "Focused ", "Workspace ", "Window ")) or detail in {
        "Full screen", "Scratchpad", "Grok Bot prompt", "Codex", "Claude Code",
    }


def recent():
    # Import the one answer saved by the version before persistent history.
    legacy = RUNTIME / "omarchy-voice-nav.answer"
    try:
        data = json.loads(legacy.read_text())
        if not all(isinstance(data.get(key), str) for key in ("question", "answer", "agent")):
            data = None
        timestamp = legacy.stat().st_mtime
    except (OSError, ValueError, AttributeError):
        data = None

    with connect() as db:
        if data and db.execute("INSERT OR IGNORE INTO history_metadata VALUES ('legacy-import')").rowcount:
            db.execute(
                """INSERT INTO requests(requested_at, source, request, status, answer, agent)
                   SELECT ?, 'Earlier answer', ?, 'Answered', ?, ?
                   WHERE NOT EXISTS(SELECT 1 FROM requests WHERE request=? AND answer=? AND source='Earlier answer')""",
                (timestamp, data["question"], data["answer"], data["agent"], data["question"], data["answer"]),
            )
        rows = db.execute(
            """SELECT requests.*, request_parents.previous_id FROM requests
               LEFT JOIN request_parents ON requests.id=request_parents.request_id
               WHERE requests.status<>'Removed'
               ORDER BY requested_at DESC, id DESC"""
        )
        return [dict(row) for row in rows if not routine_completion(row)]


def get(request_id):
    with connect() as db:
        row = db.execute(
            """SELECT requests.*, search_results.url FROM requests
               LEFT JOIN search_results ON requests.id=search_results.request_id
               WHERE requests.id=? AND requests.status<>'Removed'""",
            (request_id,),
        ).fetchone()
        return dict(row) if row is not None else None
