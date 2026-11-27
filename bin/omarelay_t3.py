"""Voice and typed routes into T3 Code: start a code task in a project, or message a thread.

A task with no project goes to the General project (~/Chat, kept from when it
held chats), for scratch coding work that belongs nowhere in particular.

T3's projects and threads are read from its local database, read-only. Starting
and messaging go through the `t3` command, which talks to the running server.
"""
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess

THREAD_LIMIT = 12000
GENERAL_ID = "05019b94-c4af-4d0f-833f-9d2bdda96385"
GENERAL_TITLE = "General"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


class T3Error(ValueError):
    pass


def database():
    return Path(os.environ.get("OMARELAY_T3_DB") or Path.home() / ".t3/userdata/statev2.sqlite")


def command():
    found = os.environ.get("OMARELAY_T3") or shutil.which("t3") or str(Path.home() / ".local/bin/t3")
    if not Path(found).exists():
        raise T3Error("T3 Code’s t3 command is unavailable.")
    return found


def _rows(query, parameters=()):
    path = database()
    if not path.exists():
        return []
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
    except sqlite3.Error:
        return []
    db.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in db.execute(query, parameters)]
    except sqlite3.Error:
        return []
    finally:
        db.close()


def projects():
    rows = _rows("SELECT project_id, title, workspace_root FROM projection_projects "
                 "WHERE deleted_at IS NULL AND archived_at IS NULL ORDER BY updated_at DESC")
    return [{"id": row["project_id"], "name": row["title"], "path": row["workspace_root"]} for row in rows]


def threads():
    rows = _rows("SELECT thread_id, project_id, title, updated_at, payload_json FROM orchestration_v2_projection_threads "
                 "WHERE deleted_at IS NULL AND archived_at IS NULL ORDER BY updated_at DESC LIMIT 200")
    result = []
    for row in rows:
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except ValueError:
            payload = {}
        if payload.get("settledAt") or payload.get("archivedAt") or payload.get("deletedAt"):
            continue
        result.append({"id": row["thread_id"], "title": payload.get("title") or row["title"],
                       "project": row["project_id"], "updated": row["updated_at"]})
    return result


def _simple(text):
    return " ".join(re.findall(r"[^\W_]+", (text or "").casefold()))


def _best(query, items, key, *, cutoff=0.72):
    wanted = _simple(query)
    if not wanted:
        return []
    exact = [item for item in items if _simple(item[key]) == wanted]
    if exact:
        return exact
    contained = [item for item in items if wanted in _simple(item[key])]
    if contained:
        return contained
    scored = sorted(((SequenceMatcher(None, wanted, _simple(item[key])).ratio(), index, item)
                     for index, item in enumerate(items)), reverse=True)
    return [item for score, _, item in scored if score >= cutoff]


def match_project(name):
    """The single project a spoken name means, or a T3Error saying why not."""
    candidates = projects()
    if not candidates:
        raise T3Error("T3 Code has no projects on this computer.")
    matches = _best(name, candidates, "name")
    if not matches:
        raise T3Error(f"No T3 project matches {name}.")
    if len(matches) > 1 and _simple(matches[0]["name"]) != _simple(name):
        raise T3Error(f"{name} matches several T3 projects: " + ", ".join(item["name"] for item in matches[:4]) + ".")
    return matches[0]


def match_thread(name):
    candidates = threads()
    matches = _best(name, candidates, "title", cutoff=0.8)
    if not matches:
        raise T3Error(f"No open T3 thread matches {name}.")
    if len(matches) > 1 and _simple(matches[0]["title"]) != _simple(name):
        raise T3Error(f"{name} matches several T3 threads: " + ", ".join(item["title"] for item in matches[:3]) + ".")
    return matches[0]


def known_thread(name, strict=False):
    if strict:
        wanted = _simple(name)
        return bool(wanted) and any(_simple(item["title"]) == wanted for item in threads())
    try:
        return bool(match_thread(name))
    except T3Error:
        return False


def project_for_path(path):
    """The T3 project whose folder holds path, closest first."""
    path = Path(path).resolve()
    best = None
    for project in projects():
        try:
            root = Path(project["path"]).resolve()
        except (OSError, TypeError):
            continue
        if path == root or root in path.parents:
            if best is None or len(str(root)) > len(str(Path(best["path"]))):
                best = project
    return best


def general_dir():
    return Path(os.environ.get("OMARELAY_GENERAL_DIR") or Path.home() / "Chat")


def general_project():
    """The project for code tasks that name none, adding it to T3 the first time."""
    folder = general_dir()
    for project in projects():
        try:
            same = Path(project["path"]).resolve() == folder.resolve()
        except (OSError, TypeError):
            same = False
        if project["id"] == GENERAL_ID or same:
            return project
    folder.mkdir(parents=True, exist_ok=True)
    project = add_project(folder, GENERAL_TITLE)
    if project is None:
        raise T3Error("T3 Code added the General project, but it is not visible yet. Try again.")
    return project


def _thread_id(output):
    try:
        data = json.loads(output)
    except ValueError:
        data = None
    if isinstance(data, dict):
        # T3 ids are UUIDs, sometimes prefixed ("mcp:…"); keep them whole.
        for key in ("threadId", "id", "thread_id"):
            if isinstance(data.get(key), str) and re.fullmatch(r"[\w:%.-]{6,200}", data[key]):
                return data[key]
        thread = data.get("thread")
        if isinstance(thread, dict) and isinstance(thread.get("id"), str):
            return thread["id"]
    found = UUID.search(output or "")
    return found[0] if found else None


def _run(args, message):
    if not message.strip() or len(message) > THREAD_LIMIT:
        raise T3Error(f"Keep the message between 1 and {THREAD_LIMIT:,} characters.")
    try:
        result = subprocess.run([command(), *args], input=message, text=True, capture_output=True,
                                timeout=60, stdin=None)
    except subprocess.TimeoutExpired as error:
        raise T3Error("T3 Code took too long to answer.") from error
    except OSError as error:
        raise T3Error("T3 Code’s t3 command could not run.") from error
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        raise T3Error(detail[-1][:200] if detail else "T3 Code refused the request.")
    return result.stdout


def start_thread(project, message, *, title=None):
    args = ["thread", "start", "--json"]
    if title:
        args += ["--title", title[:80]]
    output = _run([*args, project["id"], "-"], message)
    return _thread_id(output) or ""


def send(thread, message):
    _run(["thread", "send", "--json", thread["id"], "-"], message)
    return thread["id"]


def thread_title(thread_id):
    rows = _rows("SELECT title, payload_json FROM orchestration_v2_projection_threads WHERE thread_id=?", (thread_id,))
    if not rows:
        return None
    try:
        payload = json.loads(rows[0]["payload_json"] or "{}")
    except ValueError:
        payload = {}
    return payload.get("title") or rows[0]["title"]


def add_project(path, title):
    try:
        result = subprocess.run([command(), "project", "add", "--title", title, str(path)],
                                text=True, capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise T3Error("T3 Code could not add the project.") from error
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        raise T3Error(detail[-1][:200] if detail else "T3 Code could not add the project.")
    return project_for_path(path)


def reveal(thread_id=None):
    """Bring T3 Code forward, on the thread when there is one. Best effort."""
    if thread_id:
        subprocess.Popen(["xdg-open", f"t3code://app/threads/{thread_id}"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    focus_app()


def focus_app():
    """Focus T3 Code's window with this Hyprland's Lua dispatcher (the old
    `focuswindow class:…` form is rejected)."""
    for expression in ('hl.dsp.focus({ window = "class:com.t3tools.T3Code" })', "focuswindow class:com.t3tools.T3Code"):
        try:
            result = subprocess.run(["hyprctl", "dispatch", expression], capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.SubprocessError):
            continue
        if result.stdout.strip() == "ok":
            return True
    return False


# ----------------------------------------------------------------- grammar

T3 = r"(?:t3|t 3|tea three|t three)(?:\s+code)?"
POLITE = re.compile(r"^(?:please[, ]+)?(?:(?:can|could|would)\s+you\s+)?", re.I)


def _task(text):
    return re.sub(r"^(?:to\s+)?", "", (text or "").strip(), flags=re.I).rstrip()


def interpret(text, known_thread=known_thread):
    """("t3-start", project, task) / ("t3-send", thread, task) / ("t3-agents",), or None."""
    text = POLITE.sub("", text.strip(), count=1)
    simple = _simple(text)
    if re.fullmatch(rf"(?:(?:show|open|list)(?: me)?\s+)?(?:my\s+|the\s+)?(?:{T3}\s+)?(?:threads|agents)"
                    r"|what are my agents doing|what(?: s| is) running in " + T3, simple):
        return ("t3-agents",)
    start = re.fullmatch(
        rf"(?:(?:start|open|create|begin)\s+(?:a\s+)?(?:new\s+)?|new\s+)(?:{T3}\s+)?thread\s+(?:in|for|on)\s+"
        r"(?:(?:the|my)\s+)?(?:project\s+)?(?P<project>.+?)(?:\s+project)?(?:\s*[:,;]\s*|\s+to\s+|\s+and\s+)(?P<task>\S.*)",
        text, re.I | re.S)
    if start:
        return ("t3-start", start["project"].strip(' "'), _task(start["task"]))
    asked = re.fullmatch(
        rf"(?:ask|tell|have)\s+{T3}\s+(?:in|for|on)\s+(?:(?:the|my)\s+)?(?:project\s+)?(?P<project>.+?)(?:\s+project)?"
        r"(?:\s*[:,;]\s*|\s+to\s+)(?P<task>\S.*)",
        text, re.I | re.S)
    if asked:
        return ("t3-start", asked["project"].strip(' "'), _task(asked["task"]))
    messaged = re.fullmatch(r"(?:message|reply to|send to)\s+(?:the\s+)?(?:t3\s+)?thread\s+(?P<thread>.+?)"
                            r"(?:\s*[:,;]\s*|\s+saying\s+)(?P<task>\S.*)", text, re.I | re.S)
    if messaged:
        return ("t3-send", messaged["thread"].strip(' "'), messaged["task"].strip())
    told = re.fullmatch(r"tell\s+(?:the\s+)?(?:t3\s+)?thread\s+(?P<body>.+)", text, re.I | re.S)
    if told:
        body = told["body"]
        marks = list(re.finditer(r"\s+to\s+", body, re.I))
        if marks:
            mark = next((item for item in reversed(marks) if known_thread(body[:item.start()])), marks[0])
            return ("t3-send", body[:mark.start()].strip(' "'), body[mark.end():].strip())
    loose = re.fullmatch(r"tell\s+(?P<body>.+)", text, re.I | re.S)
    if loose:
        body = loose["body"]
        for mark in reversed(list(re.finditer(r"\s+to\s+", body, re.I))):
            name = body[:mark.start()].strip(' "')
            if len(name) > 2 and known_thread(name, strict=True):
                return ("t3-send", name, body[mark.end():].strip())
    return None
