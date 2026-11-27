import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))
sys.dont_write_bytecode = True

import omarchy_request_history as history
import omarelay_grok as grok
import omarelay_ideas as ideas
import omarelay_settings as preferences
import omarelay_t3 as t3
import omarelay_sonos as sonos

NAV = runpy.run_path(str(ROOT / "bin/omarchy-voice-nav"))
UI = runpy.run_path(str(ROOT / "bin/omarchy-voice-answer"))
NAV_GLOBALS = NAV["execute"].__globals__
GROK_WINDOW = {"address": "0xabc123", "class": "grok-bot", "title": "Grok Bot", "mapped": True}

# Fake desktop tools. Each logs its arguments; Grok Bot "opens" when a grokbot:// link arrives.
FAKE_TOOL = """#!{python}
import json, os, sys
from pathlib import Path
name = Path(sys.argv[0]).name
args = sys.argv[1:]
state = Path(os.environ["FAKE_DESKTOP"])
stdin = sys.stdin.read() if name == "wl-copy" else ""
with (state / "calls.log").open("a") as log:
    log.write(json.dumps({{"tool": name, "args": args, "stdin": stdin}}) + "\\n")
running = (state / "grok-running").exists()
if name in {{"xdg-open", "gtk-launch"}}:
    (state / "grok-running").touch()
elif name == "hyprctl" and args[:2] == ["-j", "clients"]:
    print(json.dumps([{window}] if running else []))
elif name == "hyprctl" and args[:2] == ["-j", "activewindow"]:
    focused = running and not (state / "focus-fails").exists()
    print(json.dumps({{"class": "grok-bot" if focused else "kitty"}}))
elif name == "hyprctl" and args[0] == "dispatch":
    print("error" if (state / "focus-fails").exists() or args[1].startswith("focuswindow") else "ok")
"""


class Workflows(unittest.TestCase):
    def setUp(self):
        scratch = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = scratch / "source"
        self.state = scratch / "state"
        self.runtime = scratch / "runtime"
        self.runtime.mkdir()
        self.enterContext(patch.multiple(history, STATE=self.state, RUNTIME=self.runtime))
        self.t3_db = scratch / "t3.sqlite"
        self.t3_log = scratch / "t3.log"
        self.general = scratch / "Chat"
        self.make_t3(scratch)
        self.enterContext(patch.dict(os.environ, OMARELAY_T3_DB=str(self.t3_db), OMARELAY_GENERAL_DIR=str(self.general),
                                     OMARELAY_T3=str(scratch / "t3"), T3_TEST_LOG=str(self.t3_log)))
        self.desktop = scratch / "desktop"
        self.desktop.mkdir()
        tools = scratch / "tools"
        tools.mkdir()
        for name in ("xdg-open", "gtk-launch", "hyprctl", "wtype", "wl-copy"):
            (tools / name).write_text(FAKE_TOOL.format(python=sys.executable, window=repr(GROK_WINDOW)))
            (tools / name).chmod(0o755)
        self.enterContext(patch.dict(os.environ, FAKE_DESKTOP=str(self.desktop),
                                     PATH=f"{tools}{os.pathsep}{os.environ['PATH']}"))
        self.enterContext(patch.object(grok, "time", SimpleNamespace(sleep=lambda _s: None,
                                                                     monotonic=time.monotonic)))
        self.reveal = self.enterContext(patch.object(t3, "reveal"))
        self.enterContext(patch.object(preferences, "CONFIG", scratch / "settings.json"))
        self.enterContext(patch.dict(NAV_GLOBALS, RUNTIME=self.runtime))

    def desktop_calls(self, tool=None):
        try:
            calls = [json.loads(line) for line in (self.desktop / "calls.log").read_text().splitlines()]
        except FileNotFoundError:
            return []
        return [call for call in calls if tool is None or call["tool"] == tool]

    def wait_for_tool(self, tool):
        deadline = time.monotonic() + 5
        while not self.desktop_calls(tool) and time.monotonic() < deadline:
            time.sleep(0.02)

    def test_the_five_things(self):
        interpret = NAV["interpret"]
        cases = {
            # 1. workspaces, by number and by name
            "switch to workspace 3": ("workspace", 3), "workspace five": ("workspace", 5),
            "go to code": ("workspace", 3), "music": ("workspace", 6), "switch to web": ("workspace", 2),
            "take me to the term workspace": ("workspace", 1), "chat": ("workspace", 4),
            "next workspace": ("workspace-relative", "m+1"),
            # 2. apps
            "open Firefox": ("app", "firefox"), "Spotify": ("app", "spotify"), "task manager": ("app", "task manager"),
            "open code": ("app", "code"), "T3 Code": ("app", "t3 code"), "open grok": ("app", "grok bot"),
            # 3. questions to Grok Bot
            "What is swap memory?": ("ask", "What is swap memory?"), "lisbon weather?": ("ask", "lisbon weather?"),
            "ask Grok what time is it in Tokyo": ("ask", "what time is it in Tokyo"),
            "Ask Claude, how do pipes work": ("ask", "how do pipes work"),
            "ask codex explain DNS": ("ask", "explain DNS"), "tell grok hello": ("ask", "hello"),
            "chat about the weekend": ("ask", "the weekend"), "follow up: and in Paris?": ("ask", "and in Paris?"),
            "and also what about rust": ("ask", "what about rust"), "new chat plan a trip": ("ask", "plan a trip"),
            "how do I write a script": ("ask", "how do I write a script"),
            "Quick check, please just reply OK.": ("ask", "Quick check, please just reply OK."),
            "give me three dinner ideas tonight": ("ask", "give me three dinner ideas tonight"),
            "visual studio code": ("app", "visual studio code"),
            "open chat": ("open-grok",), "ask": ("open-grok",),
            # 4. code tasks to T3
            "Start a thread in Work: fix the login page": ("task", "Work", "fix the login page"),
            "Ask T3 in Work to write the release notes": ("task", "Work", "write the release notes"),
            "in website redesign, compress the images": ("task", "website redesign", "compress the images"),
            "in afterlight, fix the bar clock": ("task", "afterlight", "fix the bar clock"),
            "dev task in Work to add tests": ("task", "Work", "add tests"),
            "code task: write a backup script": ("task", None, "write a backup script"),
            "T3: make a hello world in rust": ("task", None, "make a hello world in rust"),
            "new task: tidy my dotfiles": ("task", None, "tidy my dotfiles"),
            "write a python script to rename photos": ("task", None, "write a python script to rename photos"),
            "Tell thread theme switching to commit the change": ("t3-send", "theme switching", "commit the change"),
            "Show my agents": ("t3-agents",),
            # 5. music on Beatport
            "play nu disco top 100": ("music-play", "nu disco top 100"),
            "Play my heart playlist.": ("music-play", "my heart playlist"),
            "put on the house chart": ("music-play", "the house chart"),
            "play daft punk on youtube music": ("music-play", "daft punk on youtube music"),
            "like this track": ("music-like",), "heart this": ("music-like",), "love what's playing": ("music-like",),
            "pause": ("media", "pause"), "Pause the music.": ("media", "pause"), "resume": ("media", "play"),
            "play": ("media", "play"), "next track": ("media", "next"), "skip this song": ("media", "next"),
            "previous track": ("media", "previous"), "volume up": ("media", "volume-up"),
            "turn it down please": ("media", "volume-down"), "mute": ("media", "mute"),
            "previous workspace": ("workspace-relative", "m-1"),
            # 6. Sonos, through the Grok agent: the whole sentence goes over
            "play Bonobo on Sonos in the kitchen": ("sonos", "play Bonobo on Sonos in the kitchen"),
            "Sonos, turn the lounge down": ("sonos", "Sonos, turn the lounge down"),
            "pause the sonos": ("sonos", "pause the sonos"),
            "send this to the kitchen": ("sonos-send", "kitchen"),
            "Continue this in the quiet room on Sonos.": ("sonos-send", "quiet room"),
            "move the music to the lounge sonos": ("sonos-send", "lounge"),
            "play my evening playlist on sonnos everywhere": ("sonos", "play my evening playlist on sonnos everywhere"),
            # 7. the Deck (Baseline's set), worked out here, no agent
            "open the deck": ("deck-open",), "Show the Deck.": ("deck-open",),
            "pause the deck": ("deck", ["pause"]), "next on the deck": ("deck", ["next"]),
            "skip the deck song": ("deck", ["next"]), "resume the deck": ("deck", ["play"]),
            "deck, fill it up": ("deck", ["fill"]), "undo the deck": ("deck", ["undo"]),
            "play the deck in the kitchen": ("deck-room", "kitchen"),
            "move the deck to the quiet room on Sonos": ("deck-room", "quiet room"),
            "play the deck on the laptop": ("deck", ["where", "laptop"]),
            "play the deck everywhere": ("deck", ["everywhere"]),
            "build a two hour set for a rooftop party at sunset": ("deck", ["build", "120", "a rooftop party at sunset"]),
            "make me a set for dinner with friends for 45 minutes": ("deck", ["build", "45", "dinner with friends"]),
            "build a playlist for a halloween party": ("deck", ["build", "60", "a halloween party"]),
            "shape the deck by tempo": ("deck", ["shape", "tempo"]), "sort the set by key": ("deck", ["shape", "harmonic"]),
            "shape the deck as a party arc": ("deck", ["shape", "arc"]),
            "save tonight as Friday": ("deck", ["save", "Friday", "--all"]),
            "save what's been played": ("deck", ["save", "Played", "--played"]),
            "save the deck as Warm up": ("deck", ["save", "Warm up", "--next"]),
            "sleep in 30 minutes": ("deck", ["sleep", "30"]), "stop the music after this song": ("deck", ["sleep", "song"]),
            "set a sleep timer for an hour": ("deck", ["sleep", "60"]), "cancel the sleep timer": ("deck", ["sleep", "off"]),
            "turn on auto DJ": ("deck", ["autodj", "on"]), "auto-DJ off": ("deck", ["autodj", "off"]),
            "crossfade on": ("deck", ["crossfade", "on"]),
            "add this song to the deck": ("deck", ["grab"]), "play this next on the deck": ("deck", ["grab", "--next"]),
            "play Blue Monday next on the deck": ("deck", ["find-add", "Blue Monday", "--next"]),
            "add Hypnotized by Purple Disco Machine to the deck": ("deck", ["find-add", "Hypnotized by Purple Disco Machine"]),
            "build a two hour set from this song": ("deck", ["build-from-playing", "120"]),
            "what's next on the deck": ("deck", ["next-up"]),
            # OmaRelay's own windows
            "what can I say": ("guide",), "hey OmaRelay, open history": ("history",),
        }
        for phrase, expected in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(tuple(interpret(phrase)), expected)
        # What used to work is now an app name, never a search, a file, or a window action.
        for phrase in ("search YouTube for cats", "find file notes", "make full screen", "system snapshot"):
            with self.subTest(phrase=phrase):
                self.assertEqual(interpret(phrase)[0], "app")
        self.assertEqual(interpret("in the garden, plant things")[0], "ask")  # not a T3 project: a sentence for Grok

    def test_workspaces_use_the_lua_dispatcher(self):
        sent = []
        with patch.dict(NAV_GLOBALS, dispatch=sent.append):
            self.assertEqual(NAV["run_request"]("go to music", "Spoken"), "Workspace 6 · music")
            NAV["run_request"]("workspace two", "Typed")
            NAV["run_request"]("previous workspace", "Typed")
        self.assertEqual(sent, ["o.workspaces.focus(6)", "o.workspaces.focus(2)",
                                'hl.dsp.focus({ workspace = "m-1" })'])
        self.assertEqual(history.recent(), [])  # routine actions stay out of History
        with self.assertRaisesRegex(NAV["VoiceError"], "one to ten"):
            NAV["interpret"]("workspace 12")

    def test_apps_focus_an_open_window_or_launch(self):
        app = SimpleNamespace(get_display_name=lambda: "Spotify", launch=lambda *_: True)
        focused = []
        with patch.dict(NAV_GLOBALS, focus=focused.append, clients=lambda: [],
                        desktop_target=lambda query, _windows: (app, {"address": "0x1"} if query == "spotify" else None)):
            self.assertEqual(NAV["run_request"]("open Spotify", "Spoken"), "Switched to Spotify")
            self.assertEqual(NAV["run_request"]("launch firefox", "Spoken"), "Opened Spotify")
        self.assertEqual(focused, [{"address": "0x1"}])
        with patch.dict(NAV_GLOBALS, only_one=NAV["only_one"]):
            two = [(SimpleNamespace(get_display_name=lambda name=name: name, get_id=lambda name=name: name), None)
                   for name in ("Files", "Filezilla")]
            with self.assertRaisesRegex(NAV["VoiceError"], "Several apps match: Files, Filezilla"):
                NAV["only_one"](two)

    def test_a_question_goes_into_grok_bot_and_is_sent(self):
        self.assertEqual(NAV["run_request"]("What is swap memory?", "Spoken"), "Sent to Grok Bot")
        links = self.desktop_calls("xdg-open")
        self.assertEqual(links[0]["args"], ["grokbot://app/v1/prompt?text=What%20is%20swap%20memory%3F"])
        focus = [call["args"] for call in self.desktop_calls("hyprctl") if call["args"][0] == "dispatch"]
        self.assertEqual(focus, [["dispatch", 'hl.dsp.focus({ window = "address:0xabc123" })']])
        self.assertEqual([call["args"] for call in self.desktop_calls("wtype")], [["-k", "Return"]])
        row = history.recent()[0]
        self.assertEqual((row["request"], row["status"], row["agent"]), ("What is swap memory?", "Sent to Grok Bot", "grok"))
        self.assertIsNone(row["thread"])

    def test_grok_bot_that_cannot_be_focused_keeps_the_message_unsent(self):
        (self.desktop / "grok-running").touch()
        (self.desktop / "focus-fails").touch()
        with self.assertRaisesRegex(NAV["VoiceError"], "message is in its box; press Enter"):
            NAV["run_request"]("ask grok what is DNS", "Typed")
        self.assertEqual(self.desktop_calls("wtype"), [])
        self.assertEqual(history.recent()[0]["status"], "Failed")

    def test_a_long_or_multiline_question_is_pasted_whole(self):
        (self.desktop / "grok-running").touch()
        question = "Summarise this:\n" + "word " * 300
        self.assertEqual(grok.send(question), "Sent to Grok Bot")
        self.assertEqual(self.desktop_calls("xdg-open"), [])
        self.assertEqual(self.desktop_calls("wl-copy")[0]["stdin"], question.strip())
        self.assertEqual([call["args"] for call in self.desktop_calls("wtype")],
                         [["-M", "ctrl", "v", "-m", "ctrl"], ["-k", "Return"]])
        with self.assertRaisesRegex(grok.GrokError, "too long"):
            grok.send("x" * (grok.MESSAGE_LIMIT + 1))

    def test_open_chat_focuses_or_launches_grok_bot(self):
        self.assertEqual(NAV["execute"](("open-grok",)), "Opening Grok Bot")
        self.wait_for_tool("gtk-launch")
        self.assertEqual(self.desktop_calls("gtk-launch")[0]["args"], ["grok-bot"])
        self.assertEqual(NAV["execute"](("open-grok",)), "Switched to Grok Bot")

    def test_code_tasks_go_to_the_named_project_or_general(self):
        self.assertEqual(NAV["run_request"]("Start a thread in work: fix the login page", "Spoken"),
                         "Started a T3 task in Work")
        self.assertEqual(NAV["run_request"]("code task: write a backup script", "Typed"),
                         "Started a T3 task in General")
        self.assertEqual(NAV["run_request"]("Tell thread theme switching to commit the change", "Typed"),
                         "Sent to Theme switching")
        start, general, send = self.t3_calls()
        self.assertEqual(start["args"], ["thread", "start", "--json", "p-work", "-"])
        self.assertEqual(start["stdin"], "fix the login page")
        self.assertEqual(general["args"], ["thread", "start", "--json", t3.GENERAL_ID, "-"])
        self.assertEqual(general["stdin"], "write a backup script")
        self.assertEqual(send["args"], ["thread", "send", "--json", "t-theme", "-"])
        self.reveal.assert_any_call("11111111-2222-3333-4444-555555555555")
        rows = history.recent()
        self.assertEqual([row["status"] for row in rows], ["Sent to T3", "Started in T3", "Started in T3"])
        self.assertEqual(rows[1]["thread"], "11111111-2222-3333-4444-555555555555")
        with self.assertRaisesRegex(NAV["VoiceError"], "No T3 project matches Garden"):
            NAV["run_request"]("start a thread in Garden: plant things", "Typed")
        with self.assertRaisesRegex(NAV["VoiceError"], "No open T3 thread matches old cleanup"):
            NAV["execute"](("t3-send", "old cleanup", "again"), history.add("x", "Typed"))

    def test_general_is_added_to_t3_when_missing(self):
        import sqlite3
        db = sqlite3.connect(self.t3_db)
        with db:
            db.execute("DELETE FROM projection_projects WHERE project_id=?", (t3.GENERAL_ID,))
        db.close()
        project = t3.general_project()
        self.assertEqual(project["name"], "General")
        self.assertEqual(self.t3_calls()[0]["args"], ["project", "add", "--title", "General", str(self.general)])
        self.assertTrue(self.general.is_dir())

    def test_features_can_be_turned_off(self):
        preferences.save("questions", False)
        with self.assertRaisesRegex(NAV["VoiceError"], "Questions to Grok Bot is turned off"):
            NAV["run_request"]("what is DNS?", "Typed")
        self.assertEqual(self.desktop_calls("xdg-open"), [])

    def test_history_days_and_cleanup(self):
        first = history.add("What is virtual memory?", "Spoken")
        history.finish(first, "Sent to Grok Bot", "Grok Bot answers in its own window", agent="grok")
        failed = history.add("Open a misspelled name", "Spoken")
        history.finish(failed, "Failed", detail="No matching app")
        days = UI["history_days"](history.recent(), "memory")
        self.assertEqual([[row["id"] for row in rows] for rows in days.values()], [[first]])
        self.assertEqual(UI["history_icon"](history.get(failed)), "dialog-error-symbolic")
        self.assertEqual(UI["history_icon"](history.get(first)), "dialog-question-symbolic")
        history.remove([failed])
        self.assertEqual([row["id"] for row in history.recent()], [first])

    def test_guide_lists_the_six_things(self):
        from omarelay_guide import command_guide
        with patch.object(preferences, "missing", return_value=()):
            self.assertEqual(list(command_guide()),
                             ["Workspaces", "Apps", "Questions → Grok Bot", "Code tasks → T3", "Music", "The Deck",
                              "Sonos → Grok agent", "OmaRelay"])

    def test_deck_phrases_become_afterlight_commands(self):
        import omarelay_deck as deck
        rooms = [{"id": "RINCON_1", "name": "Kitchen"}, {"id": "RINCON_2", "name": "Kitchen TV"},
                 {"id": "RINCON_3", "name": "Quiet Room"}]
        self.assertEqual(deck.room_id("kitchen", rooms)["id"], "RINCON_1")      # the closer name, not Kitchen TV
        self.assertEqual(deck.room_id("the quiet room", rooms)["id"], "RINCON_3")
        with self.assertRaises(deck.DeckError):
            deck.room_id("garage", rooms)
        started = []
        fake = SimpleNamespace(stdout=json.dumps({"rooms": rooms}))
        with patch.object(deck.subprocess, "Popen", lambda args, **_: started.append(args)), \
             patch.object(deck.subprocess, "run", lambda *a, **k: fake), patch.object(deck, "tool", lambda: "afterlight"):
            self.assertEqual(deck.run(("deck-room", "kitchen")), "Deck playing in Kitchen")
            self.assertEqual(deck.run(("deck", ["sleep", "30"])), "Sleep timer set")
        self.assertEqual(started, [["afterlight", "deck", "where", "RINCON_1"], ["afterlight", "deck", "sleep", "30"]])
        for phrase in ("play the music", "pause", "play daft punk", "what's the set list for glastonbury"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(deck.interpret(phrase))

    def test_sonos_is_only_sonos(self):
        # Ordinary music still goes to Beatport and YouTube Music; "sonar" is not Sonos.
        interpret = NAV["interpret"]
        self.assertEqual(interpret("play nu disco top 100")[0], "music-play")
        self.assertEqual(interpret("what is sonar?")[0], "ask")

    def test_sonos_run_allows_only_the_sonos_tools(self):
        command = sonos.command("play Bonobo in the kitchen")
        self.assertEqual(command[:2], ["grok", "-p"])
        self.assertIn("play Bonobo in the kitchen", command[2])
        self.assertEqual(command[command.index("--allow") + 1], "MCPTool(sonos__*)")
        denied = {command[i + 1] for i, word in enumerate(command) if word == "--deny"}
        self.assertTrue({"Bash", "Edit", "Write", "WebFetch", "WebSearch"} <= denied)
        self.assertNotIn("--yolo", command)
        self.assertNotIn("--always-approve", command)

    def test_sonos_start_hands_off_in_the_background(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.toml"
            config.write_text('[mcp_servers.sonos]\nurl = "https://mcp.ws.sonos.com/mcp"\nenabled = true\n')
            with patch.object(sonos, "GROK_CONFIG", config), \
                    patch.object(sonos.shutil, "which", return_value="/usr/bin/grok"), \
                    patch.object(sonos.subprocess, "Popen") as popen:
                self.assertEqual(sonos.start("play jazz on sonos", 7), "Asking Sonos…")
            args = popen.call_args[0][0]
            self.assertEqual(args[-3:], ["run", "7", "play jazz on sonos"])
            self.assertTrue(popen.call_args[1]["start_new_session"])
            config.write_text('[mcp_servers.sonos]\nurl = "https://mcp.ws.sonos.com/mcp"\nenabled = false\n')
            with patch.object(sonos, "GROK_CONFIG", config), \
                    patch.object(sonos.shutil, "which", return_value="/usr/bin/grok"):
                with self.assertRaises(sonos.SonosError):
                    sonos.start("play jazz on sonos", 7)

    def test_sonos_reply_is_one_plain_line(self):
        self.assertEqual(sonos.reply("Looking up rooms…\n\n**Playing Bonobo in the Kitchen**\n"),
                         "Playing Bonobo in the Kitchen")
        self.assertEqual(sonos.reply(""), "")

    def test_music_goes_to_afterlight(self):
        calls = []
        def fake_run(command, **_kwargs):
            calls.append(command[1:])
            return SimpleNamespace(returncode=0, stdout="Playing Nu Disco Top 100\n", stderr="")
        with patch.object(NAV["subprocess"], "run", fake_run):
            self.assertEqual(NAV["execute"](("music-play", "nu disco top 100")), "Playing Nu Disco Top 100")
            NAV["execute"](("music-like",))
        self.assertEqual(calls, [["beatport", "say", "nu disco top 100"], ["like", "now"]])
        calls.clear()
        with patch.object(NAV["subprocess"], "run", fake_run), patch.object(NAV["subprocess"], "Popen"):
            NAV["execute"](("media", "next"))
            self.assertEqual(NAV["execute"](("media", "volume-up")), "Volume up")
        self.assertEqual(calls, [["media", "next"], ["raise"]])   # afterlight media next, then the volume tool
        # Play goes through afterlight (which resumes the right tab, or starts
        # the last thing picked); if that fails, the system's media keys.
        calls.clear()
        def failing_run(command, **_kwargs):
            calls.append(command[1:])
            if command[1:] == ["media", "play"] and "afterlight" in command[0]:
                return SimpleNamespace(returncode=1, stdout="", stderr="no bridge")
            out = '{"hasPlayer": true, "playing": false, "canTogglePlaying": true}' if command[1:] == ["media", "status"] else ""
            return SimpleNamespace(returncode=0, stdout=out, stderr="")
        with patch.object(NAV["subprocess"], "run", failing_run), patch.object(NAV["subprocess"], "Popen"):
            self.assertEqual(NAV["execute"](("media", "play")), "Playing")
        self.assertEqual(calls, [["media", "play"], ["media", "status"], ["media", "play"]])
        preferences.save("music", False)
        with self.assertRaisesRegex(NAV["VoiceError"], "Music is turned off"):
            NAV["execute"](("music-play", "house"))

    def make_t3(self, scratch):
        import sqlite3
        db = sqlite3.connect(self.t3_db)
        db.executescript("""
            CREATE TABLE projection_projects (project_id TEXT PRIMARY KEY, title TEXT, workspace_root TEXT,
                updated_at TEXT, deleted_at TEXT, archived_at TEXT);
            CREATE TABLE orchestration_v2_projection_threads (thread_id TEXT PRIMARY KEY, project_id TEXT,
                title TEXT, updated_at TEXT, archived_at TEXT, deleted_at TEXT, payload_json TEXT);
        """)
        db.executemany("INSERT INTO projection_projects VALUES (?, ?, ?, ?, NULL, NULL)", [
            ("p-work", "Work", str(scratch / "work"), "2026-11-26T10:00:00Z"),
            ("p-site", "Website Redesign", str(scratch / "site"), "2026-11-26T09:00:00Z"),
            (t3.GENERAL_ID, "Chat", str(scratch / "Chat"), "2026-11-26T08:00:00Z"),
        ])
        threads = [("t-theme", "p-work", "Theme switching", None), ("t-done", "p-work", "Old cleanup", "2026-11-25")]
        for ident, project, title, settled in threads:
            db.execute("INSERT INTO orchestration_v2_projection_threads VALUES (?, ?, ?, ?, NULL, NULL, ?)",
                       (ident, project, title, "2026-11-26T10:00:00Z",
                        json.dumps({"title": title, "settledAt": settled})))
        db.commit()
        db.close()
        fake = scratch / "t3"
        fake.write_text(f"""#!{sys.executable}
import json, os, sqlite3, sys
args = sys.argv[1:]
data = sys.stdin.read() if "-" in args else ""
with open(os.environ["T3_TEST_LOG"], "a") as log:
    log.write(json.dumps({{"args": args, "stdin": data}}) + "\\n")
if args[:2] == ["project", "add"]:
    db = sqlite3.connect(os.environ["OMARELAY_T3_DB"])
    title = args[args.index("--title") + 1]
    ident = {{"OmaRelay": "p-relay"}}.get(title, "p-" + title.split()[0].lower())
    db.execute("INSERT INTO projection_projects VALUES (?, ?, ?, '2026-11-26', NULL, NULL)",
               (ident, title, args[-1]))
    db.commit()
elif args[:2] == ["thread", "start"]:
    print(json.dumps({{"threadId": "11111111-2222-3333-4444-555555555555"}}))
elif args[:2] == ["thread", "send"]:
    print(json.dumps({{"ok": True}}))
""")
        fake.chmod(0o755)

    def t3_calls(self):
        try:
            return [json.loads(line) for line in self.t3_log.read_text().splitlines()]
        except FileNotFoundError:
            return []

    def test_superwhisper_response_shapes(self):
        for payload in ("Open browser", '"Open browser"', '{"result":{"text":"Open browser"}}'):
            self.assertEqual(NAV["read_transcript"](payload), "Open browser")
        for payload in (" ", '""', '{"result":" "}', '{"ok":true,"session_id":"pending"}'):
            with self.subTest(payload=payload), self.assertRaises(NAV["VoiceError"]):
                NAV["read_transcript"](payload)

    def test_relay_state_and_idea_commands_for_baseline(self):
        nav = [sys.executable, str(ROOT / "bin/omarchy-voice-nav")]
        env = {**os.environ, "XDG_STATE_HOME": str(self.state.parent / "xdg-state"),
               "XDG_RUNTIME_DIR": str(self.runtime), "XDG_CONFIG_HOME": str(self.state.parent / "xdg-config")}

        def run(*args, stdin=""):
            return subprocess.run([*nav, *args], input=stdin, text=True, capture_output=True, env=env)

        first = run("save-idea", stdin="Pin requests in History")
        second = run("save-idea", stdin="A compact layout <b>bold</b>")
        self.assertEqual((first.returncode, second.returncode), (0, 0), first.stderr + second.stderr)
        self.assertEqual(run("idea-done", first.stdout.strip()).stdout.strip(), "ok")
        bad = run("idea-done", "999")
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(bad.stderr.strip(), "That idea no longer exists.")
        self.assertEqual(run("idea-done", "1;rm").returncode, 1)
        (self.runtime / "omarchy-voice-nav.status").write_text(json.dumps(
            {"phase": "listening", "until": 9999999999999, "overlay": True}))
        state = json.loads(run("relay-state").stdout)
        self.assertEqual(state["phase"], "listening")
        self.assertEqual([idea["note"] for idea in state["ideas"]],
                         ["A compact layout <b>bold</b>", "Pin requests in History"])
        self.assertEqual([idea["completed"] for idea in state["ideas"]], [False, True])
        self.assertEqual(state["openIdeas"], 1)
        self.assertEqual(set(state["features"]),
                         {"voice", "capture_overlay", "workspaces", "apps", "questions", "tasks", "music", "sonos"})
        self.assertEqual(state["grok"], {"running": False})
        self.assertNotIn("chat", state)
        self.assertEqual([target["key"] for target in state["ideaTargets"]], ["omarelay", "afterlight"])
        self.assertEqual(state["history"], [])
        self.assertEqual(run("idea-undone", first.stdout.strip()).returncode, 0)
        self.assertEqual(json.loads(run("relay-state").stdout)["openIdeas"], 2)

    def test_ideas_start_a_t3_thread_in_the_omarelay_project(self):
        self.source.mkdir()
        self.enterContext(patch.object(ideas, "source_checkout", return_value=self.source))
        first = ideas.save("Pin requests in History")
        second = ideas.save("Add a compact layout")
        with patch.object(sys, "stdin", SimpleNamespace(read=lambda *_: "", isatty=lambda: False)):
            thread = NAV["idea_command"]("idea-thread", f"{first},{second}")
        self.assertEqual(thread, "11111111-2222-3333-4444-555555555555")
        added, started = self.t3_calls()
        self.assertEqual(added["args"], ["project", "add", "--title", "OmaRelay", str(self.source)])
        self.assertEqual(started["args"][:3], ["thread", "start", "--json"])
        self.assertEqual(started["args"][-2:], ["p-relay", "-"])
        self.assertIn("Pin requests in History", started["stdin"])
        self.assertIn("Add a compact layout", started["stdin"])
        self.assertIn("python install.py", started["stdin"])
        self.assertNotIn("worktree", started["stdin"])
        self.assertTrue(all(row["completed"] for row in ideas.archive()))
        third = ideas.save("Reuse the project")
        with patch.object(sys, "stdin", SimpleNamespace(read=lambda *_: "Edited brief", isatty=lambda: False)):
            NAV["idea_command"]("idea-thread", str(third))
        self.assertEqual(self.t3_calls()[-1]["stdin"], "Edited brief")
        self.assertEqual(len([call for call in self.t3_calls() if call["args"][:2] == ["project", "add"]]), 1)
        with self.assertRaisesRegex(NAV["VoiceError"], "open ideas"):
            NAV["idea_command"]("idea-thread", "999")

    def test_idea_threads_go_to_the_chosen_project(self):
        afterlight = self.source.parent / "afterlight"
        afterlight.mkdir()
        self.enterContext(patch.dict(os.environ, OMARELAY_AFTERLIGHT=str(afterlight)))
        self.enterContext(patch.object(sys, "stdin", SimpleNamespace(read=lambda *_: "", isatty=lambda: False)))
        first = ideas.save("Dim the bar at night")
        NAV["idea_command"]("idea-thread", str(first), "afterlight")
        added, started = self.t3_calls()
        self.assertEqual(added["args"], ["project", "add", "--title", "Afterlight 2049", str(afterlight)])
        self.assertEqual(started["args"][-2:], ["p-afterlight", "-"])
        self.assertIn("Improve Afterlight: Dim the bar at night", started["args"])
        self.assertIn("omarchy restart shell", started["stdin"])
        second = ideas.save("Recipe for soup")
        with self.assertRaisesRegex(NAV["VoiceError"], "Choose OmaRelay"):
            NAV["idea_command"]("idea-thread", str(second), "chat")
        third = ideas.save("Tidy the site")
        NAV["idea_command"]("idea-thread", str(third), "p-site")
        self.assertEqual(self.t3_calls()[-1]["args"][-2:], ["p-site", "-"])
        fourth = ideas.save("Nowhere")
        with self.assertRaisesRegex(NAV["VoiceError"], "Choose OmaRelay"):
            NAV["idea_command"]("idea-thread", str(fourth), "p-missing")
        self.assertFalse(next(row for row in ideas.archive() if row["id"] == fourth)["completed"])

    def test_install_staging_and_repeat(self):
        home = self.runtime / "home"
        settings = home / ".config/omarelay/settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text('{"voice": false}')
        install = [sys.executable, str(ROOT / "install.py"), "--home", str(home)]
        self.assertEqual(subprocess.run([*install, "--check"], capture_output=True).returncode, 1)
        subprocess.run(install, capture_output=True, check=True)
        subprocess.run([*install, "--check"], capture_output=True, check=True)
        self.assertEqual(settings.read_text(), '{"voice": false}')
        self.assertTrue(os.access(home / ".local/bin/omarchy-voice-nav", os.X_OK))
        plugin = home / ".config/omarchy/plugins/mortalfish.voice-navigation"
        manifest = json.loads((plugin / "manifest.json").read_text())
        self.assertEqual(manifest["kinds"], ["service"])
        entry = manifest["entryPoints"]["service"]
        self.assertTrue(entry.startswith("releases/"))
        self.assertIn("omarchy-voice-nav.status", (plugin / entry).read_text())
        self.assertFalse((home / ".local/bin/omarelay_jobs.py").exists())
        self.assertFalse((home / ".local/bin/omarelay_intent.py").exists())
        inventory_file = home / ".local/share/omarelay/installed-files.json"
        inventory = json.loads(inventory_file.read_text())
        obsolete = home / ".local/bin/previous-copy"
        changed = home / ".local/bin/user-edited-copy"
        obsolete.write_text("original")
        changed.write_text("user edit")
        for path in (obsolete, changed):
            inventory[str(path)] = hashlib.sha256(b"original").hexdigest()
        inventory_file.write_text(json.dumps(inventory))
        subprocess.run(install, capture_output=True, check=True)
        subprocess.run([*install, "--check"], capture_output=True, check=True)
        self.assertFalse(obsolete.exists())
        self.assertEqual(changed.read_text(), "user edit")

    def test_shared_theme_is_valid_gtk_css(self):
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk

        provider = Gtk.CssProvider()
        errors = []
        provider.connect("parsing-error", lambda _provider, _section, error: errors.append(str(error)))
        for palette in ({"background": "#16151b", "foreground": "#eadad0", "accent": "#f7a658"},
                        {"background": "#fafafa", "foreground": "#202020", "accent": "#f5d547"}):
            appearance = UI["desktop_appearance"](palette, "monospace")
            provider.load_from_string(UI["interface_css"](appearance) + UI["history_css"](appearance[0]))
        self.assertEqual(errors, [])
        self.assertEqual(UI["accent_text"]("#f5d547", "#fafafa", "#202020"), "#202020")


if __name__ == "__main__":
    unittest.main()
