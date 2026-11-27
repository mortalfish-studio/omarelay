# OmaRelay

OmaRelay runs voice and typed requests on Omarchy. It does six things:

1. **Switch workspace**, by number or by name: term 1, web 2, code 3, chat 4, video 5, music 6 (“go to code”).
2. **Open an app**, or switch to it if it is already open (“open Spotify”).
3. **Ask Grok Bot**: questions go straight into the Grok Bot app, which answers in its own window.
4. **Send a code task to T3 Code**: into a named project (“start a thread in Projects: …”, “in Afterlight, …”), or into T3’s General project when none is named (“code task: …”).
5. **Play music**: a Beatport genre’s Top 100 or one of your playlists by name (“play nu disco top 100”, “play my heart playlist”), or any artist, song, album or playlist on YouTube Music or Apple Music (“play Daft Punk on YouTube Music”, “play Rumours on Apple Music”; unnamed, it uses the service picked in Baseline’s Player tab), or “like this track” to add the playing track to <3. “Pause”, “next track” and “volume up” control whatever is playing. Needs [Baseline](https://github.com/mortalfish-studio/baseline)'s `afterlight` tool and its Beatport add-on.
6. **Sonos**: say “Sonos” anywhere in a request (“play Bonobo on Sonos in the kitchen”, “Sonos, turn the lounge down”) and the Grok agent (the `grok` command line) works out what and where, and plays it on your Sonos speakers in the background. “Send this to the kitchen” carries what the laptop is playing on in that room, from the same song and second (Baseline finds it on Apple Music there). Needs a Sonos S2 system and the Sonos MCP signed in to Grok (below).

Recent requests and ideas also show in the Relay tab of the Baseline bar panel.

## Install on Omarchy

You'll need Git, Python 3, PyGObject, GTK 4, and Libadwaita.

```sh
git clone https://github.com/mortalfish-studio/omarelay.git ~/Projects/omarelay
cd ~/Projects/omarelay
python install.py
```

The installer runs as your user and adds a shell service that shows the listening indicator. Open **OmaRelay** from the app launcher, press Super+Alt+T, or use Baseline’s Relay tab. **Settings** turns each of the six on or off and shows any missing tools.

### Optional keyboard shortcuts

For voice capture, install Superwhisper and make sure PipeWire recording is available. Add these bindings to `~/.config/hypr/bindings.lua`, using keys that are free on your system:

```lua
local omarelay = o.shell_quote(os.getenv("HOME") .. "/.local/bin/omarchy-voice-nav")
o.bind_hold("SUPER + ALT + V", "Listen for a voice command", omarelay .. " start",
  "Run the spoken command", omarelay .. " stop")
o.bind("SUPER + ALT + T", "Type an OmaRelay request", omarelay .. " compose")
```

Hold **Super+Alt+V** to speak and release to run the request. Press **Super+Alt+T** to type.

## Questions to Grok Bot

OmaRelay opens `grokbot://app/v1/prompt?text=…`, which puts the question in Grok Bot’s message box (starting the app if needed), then focuses Grok Bot with `hyprctl dispatch 'hl.dsp.focus({ window = "address:…" })'` and presses Enter with `wtype`. Messages over 1,000 characters, or with line breaks, are pasted from the clipboard instead. If Grok Bot can’t be focused, the message stays in its box unsent. Grok Bot keeps its own conversation and notifications, so OmaRelay only records that the question was sent.

Plain questions (“What is…?”, or anything ending in “?”) and “ask/chat/follow up/and also/new chat …” go to Grok Bot, as do “Ask Claude …” and “Ask Codex …”. “Open chat” brings Grok Bot forward.

## Sonos through the Grok agent

Sonos's official MCP server ([Sonos 27mcp](https://support.sonos.com/en/article/control-your-sonos-system-with-ai-using-sonos-27mcp), early access, S2 only) lets an agent play music from your services, set volume, group rooms and switch to line-in. OmaRelay hands it requests through the Grok agent's command line.

Set up once:

```sh
omarchy install ai cli grok          # if `grok` isn't installed
grok mcp add --transport http sonos https://mcp.ws.sonos.com/mcp
grok                                 # then /mcps, pick sonos, press i, sign in to Sonos in the browser
```

Then any request containing “Sonos” (or a near spelling, as dictation sometimes writes it) runs `grok -p` in the background from `~/.local/state/omarelay/sonos`, with a short brief and your words. Only the Sonos tools are allowed (`--allow "MCPTool(sonos__*)"`); the shell, file edits and the web are refused, and nothing is auto-approved beyond that. Grok is told the room names Baseline last read from your speakers (`~/.local/state/afterlight/sonos.json`, refreshed in the background when over a day old), so new or renamed rooms reach it. You see “Asking Sonos…”, then Baseline's music popup at the top of the screen (or a notification without Baseline) with the agent's one-line reply (“Playing Bonobo in the Kitchen and Lounge”), and the request lands in History. No room named: the agent uses whatever is playing. Your Sonos sign-in stays in Grok (`~/.grok/mcp_credentials.json`); OmaRelay never sees it. Turn it off in Settings → Sonos.

“Send this to the kitchen” (also “move the music to the lounge”, “continue this in the quiet room on Sonos”) runs Baseline's `afterlight sonos send <room>` in the background: the Grok agent starts the same album on Apple Music in that room, then Baseline skips to the song and second over the local network and pauses the laptop.

## Code tasks in T3 Code

“Start a thread in Projects: tidy the README”, “Ask T3 in Projects to add a test”, “In Afterlight, fix the bar clock” or “Code task in OmaRelay: …” start a T3 thread in that project. “Code task: …”, “Dev task: …”, “T3: …” and “Write a … script …” start one in T3’s **General** project (`~/Chat`), for scratch coding work with no project of its own. “Tell thread Theme switching to commit the change” messages an open thread; “Show my agents” opens Baseline’s Agents tab. OmaRelay reads T3’s projects and threads from its local database, read-only, and starts and messages threads through the `t3` command.

## Improve OmaRelay

1. Add an idea from Baseline’s Relay tab.
2. Select ideas there and send them to T3. Choose where the brief goes (OmaRelay, or Baseline), edit it, and choose **Start in T3** to start a thread in that T3 project (OmaRelay adds the project to T3 the first time).
3. Review the agent’s commit in T3, then run `python install.py` from this checkout. Reopen any OmaRelay windows to load the installed version.

The installer updates user-local files and removes files from earlier versions that you have not edited. Settings, request history, and ideas are stored separately; data from the former Jobs and projects feature is left in place but no longer used. The shell service is installed in a revision-specific directory so Quickshell can load new QML paths; the installer keeps the current and previous revisions and removes older ones.

## Command-line interface for Baseline

`omarchy-voice-nav relay-state` prints a compact JSON snapshot: listening phase, recent history (with each row’s T3 thread), ideas and idea targets, enabled features, and whether Grok Bot is running (`"grok": {"running": true}`). `save-idea` reads a note on stdin; `idea-done` and `idea-undone` take comma-separated idea numbers; `idea-thread <ids> [--project omarelay|afterlight|<T3 project id>]` starts a thread with their brief; `open-thread <id>` brings T3 forward on a thread; `submit` reads a typed request on stdin; `interpret <text>` prints what a request would do without doing it.

## Verify

```sh
python -m unittest discover -s tests -v
omarchy plugin validate plugin
desktop-file-validate share/applications/local.omarchy.OmaRelay.desktop
```
