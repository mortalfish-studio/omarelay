"""Local improvement ideas and briefs for coding agents."""

import os
import shutil
import time
from pathlib import Path

from omarchy_request_history import connect

MAX_LENGTH = 4000


def source_checkout():
    registered = Path(__file__).resolve().parent.parent / "share/omarelay/source-checkout"
    try:
        source = Path(registered.read_text().strip())
        if source.is_absolute():
            return source
    except (OSError, UnicodeError):
        pass
    return Path.home() / "Projects/omarelay"


def archive():
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM improvement_ideas ORDER BY completed, id DESC")]


def save(note, ident=None):
    note = note.strip()
    if not note or len(note) > MAX_LENGTH:
        raise ValueError(f"Enter an idea between 1 and {MAX_LENGTH:,} characters.")
    with connect() as db:
        if ident is None:
            return db.execute("INSERT INTO improvement_ideas(note, created_at) VALUES (?, ?)",
                              (note, time.time())).lastrowid
        db.execute("UPDATE improvement_ideas SET note=? WHERE id=?", (note, ident))
        return ident


def set_completed(ident, completed):
    with connect() as db:
        db.execute("UPDATE improvement_ideas SET completed=? WHERE id=?", (bool(completed), ident))


def afterlight_checkout():
    """Baseline's checkout: wherever the `afterlight` command links to."""
    if os.environ.get("OMARELAY_AFTERLIGHT"):
        return Path(os.environ["OMARELAY_AFTERLIGHT"])
    command = shutil.which("afterlight")
    if command:
        return Path(command).resolve().parent.parent
    return Path.home() / "Projects/baseline"


# Where an idea can go: OmaRelay itself, or Baseline (looks, bar panel,
# Studio).
TARGETS = {
    "omarelay": "OmaRelay",
    "afterlight": "Baseline",
}


def brief(ideas, target="omarelay"):
    closing = (
        "Implement the selected improvements below. Preserve user data and keyboard shortcuts. "
        "Run the relevant checks and describe the result. Commit the work on a new branch and report the "
        "commit ID. Leave deployment to the user: they review the change here in T3 Code"
    )
    if target == "afterlight":
        intro = (
            "Update Baseline, the Omarchy desktop system: its looks (themes), bar panel and Studio. Work in "
            f"{afterlight_checkout()} and read its README.md first. Baseline lives in plugin/mortalfish.baseline; "
            "the theme's settings and modes are in bin/afterlight. Edits to the panel's QML need "
            "`omarchy restart shell` to show.\n\n" + closing + ".\n"
        )
    else:
        intro = (
            "Update OmaRelay, the voice and typed navigation tool for Omarchy. Work in its source checkout at "
            f"{source_checkout()} and read its AGENTS.md before editing.\n\n"
            + closing + " and reinstall with `python install.py`.\n"
        )

    def section(idea):
        return f"## Idea {idea['id']}\n\n{idea['note']}"

    return intro + "\n" + "\n\n".join(section(idea) for idea in sorted(ideas, key=lambda item: item["id"]))
