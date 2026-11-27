"""Send questions and chats to the Grok Bot desktop app.

Grok Bot registers grokbot:// links. `grokbot://app/v1/prompt?text=…` opens
(or raises) the app with the text in its message box, without sending it.
OmaRelay then focuses Grok Bot and presses Enter. The link takes up to 1,000
characters on one line; longer messages go through the clipboard instead.
Grok answers in its own window and sends its own notifications.
"""

import json
import re
import subprocess
import time
import urllib.parse

CLASS = "grok-bot"
DESKTOP = "grok-bot"
LINK_LIMIT = 1000          # the app's own cap on the prompt text
MESSAGE_LIMIT = 12000


class GrokError(Exception):
    pass


def _hypr_json(topic):
    try:
        result = subprocess.run(["hyprctl", "-j", topic], capture_output=True, text=True, timeout=3, check=True)
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def window():
    """Grok Bot's window, or None."""
    for client in _hypr_json("clients") or []:
        if client.get("class") == CLASS:
            return client
    return None


def running():
    return window() is not None


def _active_class():
    active = _hypr_json("activewindow") or {}
    return active.get("class", "")


def focus(client=None):
    """Bring Grok Bot forward with this Hyprland's Lua dispatcher."""
    client = client or window()
    if client is None:
        return False
    address = client.get("address", "")
    target = f'address:{address}' if re.fullmatch(r"0x[0-9a-fA-F]+", address) else f"class:{CLASS}"
    for expression in (f'hl.dsp.focus({{ window = "{target}" }})', f"focuswindow {target}"):
        try:
            result = subprocess.run(["hyprctl", "dispatch", expression], capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.SubprocessError):
            continue
        if result.stdout.strip() == "ok":
            return True
    return False


def open_app():
    """Show Grok Bot, starting it if needed."""
    client = window()
    if client is not None:
        if not focus(client):
            raise GrokError("Couldn't bring Grok Bot forward.")
        return "Switched to Grok Bot"
    subprocess.Popen(["gtk-launch", DESKTOP], start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return "Opening Grok Bot"


def compose(question):
    message = (question or "").strip()
    if not message:
        raise GrokError("Say or type a question for Grok Bot.")
    if len(message) > MESSAGE_LIMIT:
        raise GrokError("That message is too long for Grok Bot.")
    return message


def _one_line(text):
    return re.sub(r"[\x00-\x1f\x7f  ]+", " ", text).strip()


def _wait_for_window(was_running, timeout=6.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        client = window()
        if client is not None:
            # A fresh start needs a moment for the message box to load.
            time.sleep(0.6 if was_running else 1.5)
            return window() or client
        time.sleep(0.2)
    return None


def _press(*args):
    subprocess.run(["wtype", *args], capture_output=True, timeout=5, check=True)


def send(question):
    """Put the message in Grok Bot and send it. Returns the OSD text."""
    message = compose(question)
    was_running = running()
    line = _one_line(message)
    by_link = len(line) <= LINK_LIMIT and "\n" not in message.strip()
    if by_link:
        link = "grokbot://app/v1/prompt?text=" + urllib.parse.quote(line, safe="")
        subprocess.Popen(["xdg-open", link], start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif not was_running:
        open_app()
    client = _wait_for_window(was_running)
    if client is None:
        raise GrokError("Grok Bot didn't open.")
    if not focus(client) or _active_class() != CLASS:
        if by_link:
            raise GrokError("Couldn't focus Grok Bot. The message is in its box; press Enter.")
        raise GrokError("Couldn't focus Grok Bot.")
    try:
        if not by_link:
            # Long or multi-line: paste it whole, keeping the line breaks.
            subprocess.run(["wl-copy"], input=message, text=True, timeout=5, check=True)
            time.sleep(0.15)
            _press("-M", "ctrl", "v", "-m", "ctrl")
            time.sleep(0.3)
        _press("-k", "Return")
    except (OSError, subprocess.SubprocessError) as error:
        raise GrokError("Couldn't send the message to Grok Bot. It's in the box; press Enter.") from error
    return "Sent to Grok Bot"
