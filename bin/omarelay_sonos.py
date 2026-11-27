"""Sonos through the Grok agent: anything said with "Sonos" in it goes to
`grok -p` in the background, with only the Sonos MCP's tools allowed, and the
agent's one-line reply comes back as a notification.

Setup, once: `grok mcp add --transport http sonos https://mcp.ws.sonos.com/mcp`,
then in `grok`, `/mcps`, pick sonos and press `i` to sign in to your Sonos
account (S2 systems). The sign-in stays in Grok; OmaRelay never sees it."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib

import omarchy_request_history as history

SERVER = "sonos"
GROK_CONFIG = Path(os.environ.get("GROK_HOME") or Path.home() / ".grok") / "config.toml"
# A folder of its own, so Grok's remembered answers for these runs stay here.
WORKDIR = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "omarelay/sonos"
TIMEOUT = 150
# "Sonos", and the ways dictation tends to spell it.
SAID = re.compile(r"\b(?:son+o'?s|sono's|sonoss)\b", re.I)

BRIEF = """You control the user's Sonos speakers with the {server} tools, and nothing else.

Their request, as they said it: «{request}»

- Work out the room or rooms from their words (rooms may be said loosely: "the lounge", "kitchen", "everywhere"). Look up the real room names first.
- No room named: use the room or group that's playing now; if nothing is playing, use the room played most recently.
- "Play X": find X in their Sonos favourites, playlists or music services and start it there.
- Volume, pause, skip, grouping ("add the kitchen", "everywhere"), line-in: do just that.
- Don't ask questions: nobody can answer. Make the most sensible choice.

Reply with one short line, under 90 characters, saying what you did, for example "Playing Bonobo in the Kitchen and Lounge". If it couldn't be done, one short line saying why."""


class SonosError(Exception):
    pass


def configured():
    """Is the Sonos server in Grok's config (and switched on)?"""
    try:
        servers = tomllib.loads(GROK_CONFIG.read_text()).get("mcp_servers", {})
    except (OSError, tomllib.TOMLDecodeError):
        return False
    entry = servers.get(SERVER)
    return isinstance(entry, dict) and entry.get("enabled", True) is not False


def mentions(text):
    return bool(SAID.search(text))


def command(request):
    """The grok run: headless, Sonos tools allowed, shell, files and web refused."""
    prompt = BRIEF.format(server=SERVER, request=request.replace("»", "")[:600])
    return ["grok", "-p", prompt, "--allow", f"MCPTool({SERVER}__*)",
            "--deny", "Bash", "--deny", "Edit", "--deny", "Write", "--deny", "WebFetch", "--deny", "WebSearch",
            "--max-turns", "12", "--no-auto-update"]


def start(request, request_id):
    """Hand the request over and return at once; the result arrives as a notification."""
    if not shutil.which("grok"):
        raise SonosError("Sonos needs the Grok agent (grok). Install it with: omarchy install ai cli grok")
    if not configured():
        raise SonosError("Sonos isn't set up in Grok yet. Open OmaRelay Settings for the steps")
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "run", str(request_id or ""), request],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return "Asking Sonos…"


def reply(output):
    """The agent's last line, kept short and plain."""
    lines = [line.strip() for line in (output or "").splitlines() if line.strip()]
    line = re.sub(r"[`*_#>]", "", lines[-1]) if lines else ""
    return line[:120]


def notify(headline, detail):
    try:
        subprocess.run(["omarchy-notification-send", "--app-name", "Baseline", headline, detail],
                       timeout=5, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


def run(request_id, request):
    WORKDIR.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(command(request), cwd=WORKDIR, capture_output=True, text=True, timeout=TIMEOUT,
                                stdin=subprocess.DEVNULL)
        answer = reply(result.stdout)
        failed = result.returncode != 0 or not answer
        if failed:
            answer = reply(result.stderr) or "Grok couldn't reach Sonos"
            if re.search(r"401|unauthori[sz]ed|needs-auth|sign in|login", result.stderr + result.stdout, re.I):
                answer = "Sign in to Sonos again: grok, then /mcps, sonos, i"
    except subprocess.TimeoutExpired:
        failed, answer = True, "Sonos took too long to answer"
    except OSError:
        failed, answer = True, "Couldn't start the Grok agent"
    notify("Sonos" if not failed else "Sonos didn't play", answer)
    if request_id:
        history.finish(int(request_id), "Failed" if failed else "Done by Grok", answer, agent="grok-sonos")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "run":
        run(sys.argv[2], sys.argv[3])
    else:
        sys.exit("usage: omarelay_sonos.py run <request id> <request>")
