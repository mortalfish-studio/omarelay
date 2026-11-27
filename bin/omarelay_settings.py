"""Preferences and local capability checks shared by the OmaRelay entry points."""
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "omarelay/settings.json"
FEATURES = {
    "voice": ("Voice input", "Hold Super+Alt+V to dictate with Superwhisper.", ("superwhisper", "pw-record")),
    "capture_overlay": ("Capture indicator", "Show the themed listening and transcription indicator.", ()),
    "workspaces": ("Workspaces", "Switch workspace by number or name: term, web, code, chat, video, music.", ()),
    "apps": ("Apps", "Open an app, or switch to it if it is already open.", ()),
    "questions": ("Questions to Grok Bot", "Send questions straight into the Grok Bot app.", ("xdg-open", "wtype")),
    "tasks": ("Code tasks to T3", "Start a T3 Code thread in a named project, or in General.", ()),
    "music": ("Music", "Play Beatport charts and playlists, or anything on YouTube Music or Apple Music, heart the playing track, pause, skip and change the volume.", ()),
    "sonos": ("Sonos", "Say \u201cSonos\u201d and the Grok agent plays it, changes the volume or groups rooms on your Sonos speakers, in the background. “Send this to the kitchen” carries the laptop’s song on there. Needs the Sonos MCP signed in to Grok: grok, /mcps, sonos, i.", ("grok",)),
}
# Names you can say for Grok Bot besides "Grok": "Ask Alex, …".
ASSISTANTS = {"grok": ("Grok Bot", "Answers questions in its own window.")}
EXTRA_NAMES = {"claude", "claude code", "codex", "code x", "groq", "grock", "grok", "grok bot", "grokbot", "t3"}


def name_tokens(name):
    return " ".join(re.findall(r"[^\W_]+", name.casefold()))


def assistant_names(values=None):
    names = (load() if values is None else values).get("assistant_names")
    if not isinstance(names, dict):
        return {}
    return {key: name for key, name in names.items()
            if key in ASSISTANTS and isinstance(name, str) and 1 <= len(name_tokens(name)) <= 48}


def save_assistant_name(agent, name):
    name = " ".join(name.split())
    names = assistant_names()
    if not name:
        names.pop(agent, None)
    else:
        key = name_tokens(name)
        if len(name) > 48 or not key or not re.fullmatch(r"[^\W_]+(?:[ -][^\W_]+)*", name):
            raise ValueError("Use up to 48 letters or numbers, separated by spaces or hyphens.")
        reserved = EXTRA_NAMES | {name_tokens(label) for label, _ in ASSISTANTS.values()} | {
            name_tokens(value) for value in ASSISTANTS
        }
        occupied = reserved | {name_tokens(value) for other, value in names.items() if other != agent}
        overlaps_name = any(key == value or key.startswith(value + " ") or value.startswith(key + " ")
                            for value in occupied)
        if overlaps_name or key.split()[0] in {"a", "about", "follow", "new", "question", "the"}:
            raise ValueError("Choose a name that is different from OmaRelay commands and other assistants.")
        names[agent] = name
    save("assistant_names", names)


def load():
    try:
        values = json.loads(CONFIG.read_text())
        return values if isinstance(values, dict) else {}
    except (OSError, ValueError):
        return {}


def save(key, value):
    values = load()
    values[key] = value
    CONFIG.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    metadata = json.dumps(values, indent=2) + "\n"
    staged = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=CONFIG.parent, delete=False) as file:
            staged = Path(file.name)
            file.write(metadata)
        staged.replace(CONFIG)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def enabled(key, values=None):
    return (load() if values is None else values).get(key) is not False


def missing(key):
    return tuple(command for command in FEATURES[key][2] if not shutil.which(command))


def feature_install(key):
    unavailable = set(missing(key))
    if not unavailable:
        return None
    if key == "voice" and "superwhisper" in unavailable:
        return ("Install Superwhisper…", ["omarchy", "install", "dictation", "superwhisper"])
    packages = {"pw-record": "pipewire", "wtype": "wtype", "xdg-open": "xdg-utils"}
    wanted = sorted({packages[command] for command in unavailable if command in packages})
    if wanted:
        return ("Install tools…", ["omarchy", "install", "app", FEATURES[key][0], " ".join(wanted)])
    return None
