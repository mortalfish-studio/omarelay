# OmaRelay

Maintain OmaRelay in this Git checkout. Edit the source here or in an assigned Git worktree. The installed copies are deployment targets.

- `bin/` contains the Python command router, GTK windows, and local application modules.
- `plugin/` contains the voice capture indicator service (the bar UI lives in Baseline). Use native shell components and theme tokens. Treat labels and command output as plain text.
- `share/omarelay/skills/omarelay/SKILL.md` is the in-app help. Update it and the command guide when user-facing behavior changes.
- Preserve settings, SQLite records, installed entry points, known voice phrases, and keyboard shortcuts during upgrades.
- Run `python -m unittest discover -s tests -v` and validate any changed plugin or launcher. Use temporary state and fake agents for tests.
- An agent working on an improvement (usually a T3 Code thread started from Ideas) should commit its changes on a branch and report the commit ID and verification. The user reviews in T3 and deploys from the maintained checkout.
