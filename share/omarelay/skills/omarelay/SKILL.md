---
name: omarelay
description: Explain OmaRelay’s Omarchy voice and typed commands: switching workspaces, opening apps, sending questions to Grok Bot, sending code tasks to T3 Code, and playing music on Beatport. Use when a user asks how to do something in OmaRelay.
---

# OmaRelay

OmaRelay does five things, by voice (hold **Super+Alt+V**, speak, release) or typed (**Super+Alt+T**, or the Relay tab in Baseline):

## Switch workspace

- By name: “Go to code”, “Switch to web”, “Music”. The names are **term** 1, **web** 2, **code** 3, **chat** 4, **video** 5 and **music** 6.
- By number: “Workspace three”, “Desktop 7”. Numbers count on the focused monitor.
- “Next workspace”, “Previous workspace”, “Go back”.

## Open an app

“Open Spotify”, “Launch Firefox”, or just “Firefox”. OmaRelay switches to the app if it is open and starts it if not. Apps have fixed workspaces, so the app’s workspace comes with it. If several apps match, say the full name.

## Ask Grok Bot

Questions go straight into the Grok Bot app, which answers in its own window and sends its own notifications.

- Any question: “What is swap memory?”, or anything ending in a question mark.
- “Ask …”, “Chat about …”, “Follow up …”, “And also …”, “New chat …”, or “Ask Grok, …”. “Ask Claude …” and “Ask Codex …” also go to Grok Bot.
- “Open chat” brings Grok Bot forward. A bare “chat” is the chat workspace.
- Give Grok Bot another name in **Settings** and “Ask <name>, …” works too.

Grok Bot keeps its own conversation, so a follow-up is just the next message.

## Send a code task to T3

Coding work runs as T3 Code agent threads.

- In a project: “Start a thread in Projects: tidy the README”, “Ask T3 in Projects to add a test”, “In Afterlight, fix the bar clock”, “Code task in OmaRelay: …”.
- With no project: “Code task: write a backup script”, “Dev task: …”, “T3: …”, or “Write a Python script to rename photos”. These go to T3’s **General** project (~/Chat), a scratch project for work that belongs nowhere in particular.
- “Tell thread Theme switching to commit the change” messages an open thread by its title.
- “Show my agents” opens Baseline’s Agents tab.

Only clearly code-shaped requests go to T3; a plain question goes to Grok Bot. After a task starts, T3 Code comes forward on the new thread.

## Music

- A genre chart: “Play nu disco top 100”, “Put on the house chart”, “Play the top 100” (all genres). Funky, jackin, deep, tech, afro, melodic, indie, organic, progressive, techno, drum and bass and UK garage all work.
- Your playlists by name: “Play my heart playlist” (or “favourites”) for **<3**, “Play funky practice”, “Play liked tracks”.
- Anything else on YouTube Music: “Play Daft Punk on YouTube Music”, “Play the album Random Access Memories”, “Play the artist Purple Disco Machine” (shuffles their songs), “Play Hypnotized by Purple Disco Machine”. A name that isn’t a Beatport chart or playlist goes to YouTube Music on its own.
- “Like this track” (or “heart this”) hearts what’s playing and, when it’s Beatport, adds it to <3.

- Whatever is playing, Beatport or YouTube: “Pause”, “Resume” (or just “Play”), “Next track”, “Skip this song”, “Previous track”, “Volume up”, “Turn it down”, “Mute”.

Charts and playlists start in the open Beatport window, so you stay where you are. This uses the Baseline bar’s `afterlight` tool and its Beatport add-on.

## The Deck

Baseline's Deck (the set of songs on workspace 7) by plain phrases, worked out on the spot without an agent. Say “deck” (or “set”):

- “Open the deck” pops it up.
- “Play the deck” · “Pause the deck” · “Next on the deck” · “Back on the deck” · “Undo the deck” · “Shuffle the deck” · “Fill the deck” (Grok adds five that fit).
- Where it plays: “Play the deck in the kitchen”, “Move the deck to the quiet room”, “Play the deck everywhere”, “Play the deck on the laptop”.
- “Build a two hour set for a rooftop party at sunset” (or “make me a set for dinner with friends for 45 minutes”): Grok builds it in the background; an hour when no length is said.
- “Shape the deck by tempo” (also energy, key, a party arc, smooth).
- “Save tonight as Friday” (the whole night), “Save what's been played”, “Save the deck as Warm up” (what's to come).
- “Sleep in 30 minutes”, “Stop the music after this song”, “Cancel the sleep timer”.
- “Turn on auto DJ” / “Auto DJ off”, “Crossfade on” (Sonos).
- “Add this song to the deck” (what you're hearing, from any app; “play this next on the deck” puts it next), “Play Blue Monday next on the deck”, “Add Hypnotized by Purple Disco Machine to the deck” (found on your music service).
- “Build a set from this song” (or “a two hour set from this song”): grows a set from what's playing.
- “What's next on the deck?” answers in the music popup.

## History, Settings, and What can I say?

Questions, code tasks and anything that failed are listed in **History** (“Open history”). Search it, open a task’s thread in T3, edit and run a request again, or remove it. **Settings** turns each of the five on or off and names Grok Bot. “What can I say?” lists example phrases. In an OmaRelay window, **Alt+1** to **Alt+4** switch between Type a request, History, Settings and What can I say?
