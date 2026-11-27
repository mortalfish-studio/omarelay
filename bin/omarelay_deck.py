"""The Deck (Baseline's set of songs) by voice: "play the deck in the kitchen",
"build a two hour set for a rooftop party", "auto DJ on". Each phrase becomes
one `afterlight deck …` command, worked out here without any agent, so it's
instant and predictable. Anything else falls through to the other routes."""

import json
import re
import shutil
import subprocess
from pathlib import Path

DECK = r"(?:the\s+)?(?:deck|dec|deque|set)"
NUMBERS = {"a": 1, "an": 1, "one": 1, "half an": 0.5, "half a": 0.5, "two": 2, "three": 3, "four": 4,
           "fifteen": 15, "twenty": 20, "thirty": 30, "forty five": 45, "forty-five": 45, "sixty": 60, "ninety": 90}
AMOUNT = r"(?P<n>\d+(?:\.\d+)?|half an?|an?|one|two|three|four|fifteen|twenty|thirty|forty[ -]five|sixty|ninety)"
UNIT = r"(?P<unit>hours?|hrs?|minutes?|mins?)"
SHAPES = {"tempo": "tempo", "bpm": "tempo", "speed": "tempo", "energy": "energy", "key": "harmonic", "keys": "harmonic",
          "harmonic": "harmonic", "harmonically": "harmonic", "arc": "arc", "party arc": "arc", "smooth": "smooth",
          "smoothly": "smooth", "smooth tempo": "smooth"}

OPEN = re.compile(rf"^(?:open|show|pop up|bring up)\s+{DECK}$", re.I)
TRANSPORT = re.compile(rf"^(?P<verb>play|start|resume|pause|stop|next|skip|back|previous|go back|undo|fill|shuffle|clear)"
                       rf"(?:\s+(?:on|in|up)?\s*{DECK})(?:\s+song)?$", re.I)
TRANSPORT_AFTER = re.compile(rf"^{DECK},?\s+(?P<verb>play|resume|pause|stop|next|skip|back|previous|undo|fill(?:\s+it)?(?:\s+up)?|shuffle)$", re.I)
WHERE = re.compile(rf"^(?:play|move|put|send|take)\s+{DECK}\s+(?:in|to|on|into)\s+(?:the\s+)?(?P<room>.+?)$", re.I)
EVERYWHERE = re.compile(rf"^(?:play\s+)?{DECK}\s+everywhere$|^(?:play|put)\s+{DECK}\s+(?:in\s+)?(?:every\s+room|all\s+rooms)$", re.I)
BUILD = re.compile(rf"^(?:build|make|create|put together)\s+(?:me\s+|us\s+)?(?:an?\s+)?(?:(?P<n1>[\w.-]+(?:\s+\w+)?)[\s-]+(?P<unit1>hours?|hrs?|minutes?|mins?)\s+)?"
                   rf"(?:deck|set|playlist|dj set|mix)\s+(?:for|of|about|with)\s+(?P<brief>.+?)"
                   rf"(?:\s+for\s+{AMOUNT}\s+{UNIT})?$", re.I)
SHAPE = re.compile(rf"^(?:shape|sort|order|arrange)\s+{DECK}\s+(?:by|as|for|into|in)\s+(?:an?\s+)?(?P<how>[\w ]+?)$", re.I)
SAVE = re.compile(rf"^save\s+(?P<what>{DECK}|tonight|the night|what'?s\s+(?:been\s+)?played)(?:\s+as\s+(?P<name>.+?))?$", re.I)
SLEEP = re.compile(rf"^(?:(?:set\s+(?:a\s+)?)?sleep(?:\s+timer)?|stop\s+{DECK}|stop\s+the\s+music)\s+(?:in|for|after)\s+(?:{AMOUNT}\s+{UNIT}|(?P<song>this\s+song|the\s+song))$", re.I)
SLEEP_OFF = re.compile(r"^(?:cancel|turn off)\s+(?:the\s+)?sleep(?:\s+timer)?$|^sleep(?:\s+timer)?\s+off$", re.I)
AUTODJ = re.compile(r"^(?:(?:turn|switch)\s+(?P<pre>on|off)\s+(?:the\s+)?auto[\s-]?d\.?\s?j\.?|auto[\s-]?d\.?\s?j\.?\s+(?P<post>on|off))$", re.I)
THIS = r"(?:this|this\s+(?:song|track|tune|one)|what'?s\s+playing|the\s+song\s+that'?s\s+playing)"
GRAB = re.compile(rf"^(?:add|put|save)\s+{THIS}\s+(?:to|on|in|into)\s+{DECK}(?P<next>\s+next)?$|^(?:play|put)\s+{THIS}\s+next\s+on\s+{DECK}$", re.I)
FIND_ADD = re.compile(rf"^(?:add|put|queue)\s+(?P<what>.+?)\s+(?:to|on|in|into)\s+{DECK}(?P<next>\s+next)?$"
                      rf"|^play\s+(?P<what2>.+?)\s+next\s+on\s+{DECK}$", re.I)
GROW = re.compile(rf"^(?:build|make|grow|start)\s+(?:me\s+)?(?:an?\s+)?(?:(?P<n>[\w.-]+(?:\s+\w+)?)[\s-]+(?P<unit>hours?|hrs?|minutes?|mins?)\s+)?"
                  rf"(?:deck|set|playlist|dj set|mix)\s+(?:from|out of|based on|around)\s+{THIS}$", re.I)
NEXT_UP = re.compile(rf"^(?:what'?s|what\s+is|what\s+comes)\s+(?:up\s+)?next(?:\s+on\s+{DECK})?$", re.I)
CROSSFADE = re.compile(r"^(?:(?:turn|switch)\s+(?P<pre>on|off)\s+crossfade|crossfade\s+(?P<post>on|off))$", re.I)


class DeckError(Exception):
    pass


def amount(n, unit):
    """Minutes from a spoken number and unit."""
    n = n.lower().replace("-", " ").strip()
    value = float(n) if re.fullmatch(r"\d+(?:\.\d+)?", n) else NUMBERS.get(n)
    if value is None:
        return None
    return round(value * (60 if unit.lower().startswith("h") else 1))


def interpret(raw):
    """("deck-open",), ("deck", [afterlight deck args]) or ("deck-room", room
    words), or None when it isn't about the Deck."""
    text = re.sub(r"[.!?]+$", "", raw.strip()).strip()
    text = re.sub(r"\s+please$", "", text, flags=re.I)
    if OPEN.match(text):
        return ("deck-open",)
    if m := AUTODJ.match(text):
        return ("deck", ["autodj", (m["pre"] or m["post"]).lower()])
    if m := CROSSFADE.match(text):
        return ("deck", ["crossfade", (m["pre"] or m["post"]).lower()])
    if SLEEP_OFF.match(text):
        return ("deck", ["sleep", "off"])
    if m := SLEEP.match(text):
        if m["song"]:
            return ("deck", ["sleep", "song"])
        minutes = amount(m["n"], m["unit"])
        if minutes:
            return ("deck", ["sleep", str(max(1, min(240, minutes)))])
    if m := GROW.match(text):
        minutes = amount(m["n"], m["unit"]) if m["n"] and m["unit"] else 60
        return ("deck", ["build-from-playing", str(max(10, min(240, minutes or 60)))])
    if NEXT_UP.match(text):
        return ("deck", ["next-up"])
    if m := GRAB.match(text):
        return ("deck", ["grab"] + (["--next"] if m["next"] or re.search(r"\bnext\b", text, re.I) else []))
    if m := FIND_ADD.match(text):
        what = (m["what"] or m["what2"]).strip()[:150]
        return ("deck", ["find-add", what] + (["--next"] if m["next"] or m["what2"] else []))
    if m := BUILD.match(text):
        minutes = 60
        if m["n1"] and m["unit1"]:
            minutes = amount(m["n1"], m["unit1"]) or 60
        elif m["n"] and m["unit"]:
            minutes = amount(m["n"], m["unit"]) or 60
        return ("deck", ["build", str(max(10, min(240, minutes))), m["brief"].strip()[:300]])
    if m := SHAPE.match(text):
        how = SHAPES.get(re.sub(r"\s+(?:mix|order)$", "", m["how"].lower().strip()))
        if how:
            return ("deck", ["shape", how])
    if m := SAVE.match(text):
        what = m["what"].lower()
        part = "--played" if "played" in what else "--all" if "night" in what else "--next"
        name = (m["name"] or "").strip()[:80] or ("Tonight" if part == "--all" else "Played" if part == "--played" else "The set")
        return ("deck", ["save", name, part])
    if EVERYWHERE.match(text):
        return ("deck", ["everywhere"])
    if m := WHERE.match(text):
        room = re.sub(r"\s+(?:on\s+)?(?:son+o'?s|sono's)$", "", m["room"].strip(), flags=re.I)
        if re.fullmatch(r"(?:the\s+)?(?:laptop|computer|speakers?|here)", room, re.I):
            return ("deck", ["where", "laptop"])
        return ("deck-room", room)
    if m := TRANSPORT.match(text) or TRANSPORT_AFTER.match(text):
        verb = m["verb"].lower().split()[0]
        verb = {"start": "play", "resume": "play", "stop": "pause", "skip": "next", "back": "previous",
                "go": "previous"}.get(verb, verb)
        return ("deck", [verb])
    return None


def tool():
    return shutil.which("afterlight") or str(Path.home() / ".local/bin/afterlight")


def room_id(words, rooms):
    """The Sonos room a spoken name means, from `afterlight deck rooms`."""
    said = set(re.findall(r"\w+", words.lower())) - {"the", "room", "sonos"}
    best, score = None, 0
    for room in rooms:
        name = set(re.findall(r"\w+", str(room.get("name", "")).lower())) - {"the", "room", "sonos"}
        hit = len(said & name)
        if hit > score or (hit == score and best and len(name) < len(set(re.findall(r"\w+", best["name"].lower())))):
            best, score = room, hit
    if not best or not score:
        raise DeckError(f"No Sonos room called “{words[:40]}”")
    return best


def run(intent):
    """Do it; a few words on what happened. Long ones (build) run in the
    background and Baseline says when they land."""
    if intent[0] == "deck-open":
        try:
            subprocess.Popen(["omarchy-shell", "mortalfish.baseline", "deck"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            raise DeckError("The Deck needs the Baseline bar") from None
        return "Deck"
    if intent[0] == "deck-room":
        try:
            out = subprocess.run([tool(), "deck", "rooms"], capture_output=True, text=True, timeout=15).stdout
            rooms = json.loads(out).get("rooms", [])
        except (OSError, subprocess.SubprocessError, ValueError):
            raise DeckError("Couldn't find the Sonos rooms") from None
        room = room_id(intent[1], rooms)
        args = ["where", room["id"]]
        done = f"Deck playing in {room['name'][:40]}"
    else:
        args = intent[1]
        done = {"build": "Grok is building the set…", "fill": "Grok is filling the Deck…", "play": "Playing the Deck",
                "pause": "Paused the Deck", "next": "Next on the Deck", "previous": "Back on the Deck",
                "undo": "Undone", "shuffle": "Shuffled the Deck", "clear": "Cleared the Deck",
                "everywhere": "Deck playing everywhere", "where": "Deck on the laptop", "shape": "Shaped the Deck",
                "save": f"Saved as {args[1] if len(args) > 1 else ''}", "autodj": f"Auto-DJ {args[-1]}",
                "crossfade": f"Crossfade {args[-1]}",
                "grab": "Adding it to the Deck…", "find-add": f"Finding {args[1][:40] if len(args) > 1 else ''}…",
                "build-from-playing": "Grok is growing a set from this song…", "next-up": "What's next…", "sleep": "Sleep timer set" if args[-1] != "off" else "Sleep timer off"}[args[0]]
    try:
        subprocess.Popen([tool(), "deck", *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        raise DeckError("The Deck needs afterlight (the Baseline bar's tool)") from None
    return done
