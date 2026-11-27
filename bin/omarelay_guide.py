"""What OmaRelay understands: the six things it does, with example phrases."""
import omarelay_settings as preferences


def command_guide():
    values = preferences.load()

    def available(feature):
        return preferences.enabled(feature, values) and not preferences.missing(feature)

    nickname = preferences.assistant_names(values).get("grok")
    guide = {}
    if available("workspaces"):
        guide["Workspaces"] = [
            ("Go to code", "Workspaces by name: term 1, web 2, code 3, chat 4, video 5, music 6."),
            ("Workspace three", "Or by number, one to ten, on this monitor."),
            ("Next workspace", "Or “previous workspace”."),
        ]
    if available("apps"):
        guide["Apps"] = [
            ("Open Spotify", "Switch to the app if it is open, or start it."),
            ("Firefox", "A bare app name works too."),
        ]
    if available("questions"):
        guide["Questions → Grok Bot"] = [
            ("What is swap memory?", "A question goes straight into Grok Bot, which answers in its own window."),
            ("Ask Grok, plan a weekend in Lisbon", "“Ask”, “chat”, “follow up” or “new chat” send anything to Grok Bot."),
            ("Open chat", "Bring Grok Bot forward."),
        ]
        if nickname:
            guide["Questions → Grok Bot"].insert(2, (f"Ask {nickname}, what is DNS?", "Your other name for Grok Bot."))
    if available("tasks"):
        guide["Code tasks → T3"] = [
            ("Start a thread in Projects: tidy the README", "A T3 Code agent thread in that project."),
            ("In Afterlight, fix the bar clock", "Name a project first, then the task."),
            ("Code task: write a backup script", "No project: it goes to T3’s General project."),
            ("Tell thread Theme switching to commit", "Message an open T3 thread by its title."),
            ("Show my agents", "Baseline’s Agents tab: what T3 is working on."),
        ]
    if available("music"):
        guide["Music"] = [
            ("Play nu disco top 100", "A genre’s Top 100 starts in the open Beatport window; you stay where you are."),
            ("Play my heart playlist", "Your Beatport playlists by name: “<3” is “heart” or “favourites”."),
            ("Play Daft Punk on YouTube Music", "An artist, song, album or playlist; anything that isn’t a Beatport chart or playlist goes to YouTube Music, or Apple Music if you picked that in Baseline’s Player tab."),
            ("Play Rumours on Apple Music", "The same, on Apple Music: a song plays within its album, an artist plays their top songs."),
            ("Play something for a sunset dinner", "No clear match plays nothing: Baseline's Player tab opens with the closest ones and Grok's ideas."),
            ("Like this track", "Heart the playing track and add it to <3."),
            ("Pause · Next track · Volume up", "Control whatever is playing, Beatport or YouTube."),
        ]
        guide["The Deck"] = [
            ("Open the deck · Pause the deck · Next on the deck", "Baseline’s set of songs, on workspace 7."),
            ("Play the deck in the kitchen", "Moves the set to a Sonos room (or “everywhere”, “on the laptop”)."),
            ("Build a two hour set for a rooftop party", "Grok builds it in the background and it lands in the Deck."),
            ("Shape the deck by tempo · Turn on auto DJ", "Also energy or key; Auto-DJ keeps the night going."),
            ("Save tonight as Friday · Sleep in 30 minutes", "Keep the night as a set; stop the music later."),
            ("Add this song to the deck · Play Blue Monday next on the deck", "What you're hearing, or any song by name."),
            ("Build a set from this song · What's next on the deck?", "Grow a set from what's playing; hear what's coming."),
        ]
    if available("sonos"):
        guide["Sonos → Grok agent"] = [
            ("Play Bonobo on Sonos in the kitchen", "Say “Sonos” and the Grok agent finds it and plays it in that room."),
            ("Sonos, turn the lounge down", "Volume, pause, skip, line-in."),
            ("Play my evening playlist on Sonos everywhere", "Grouping: “everywhere”, or “add the kitchen”."),
        ]
    guide["OmaRelay"] = [
        ("Hold Super+Alt+V", "Speak, then release to run it."),
        ("Super+Alt+T", "Type a request instead."),
        ("Open history · settings · What can I say?", "OmaRelay’s own windows."),
    ]
    return guide
