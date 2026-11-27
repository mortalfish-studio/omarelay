#!/usr/bin/env python3
"""Install or verify the user-local OmaRelay application."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parent
PLUGIN = "mortalfish.voice-navigation"


def files_under(directory):
    return sorted(path for path in directory.rglob("*") if path.is_file()
                  and "__pycache__" not in path.parts and not path.name.startswith("."))


def package(home, config):
    local = home / ".local"
    for directory in ("bin", "share"):
        for source in files_under(ROOT / directory):
            yield local / source.relative_to(ROOT), source.read_bytes(), source.stat().st_mode & 0o777
    yield local / "share/omarelay/source-checkout", os.fsencode(f"{ROOT}\n"), 0o600

    plugin = ROOT / "plugin"
    manifest = json.loads((plugin / "manifest.json").read_text())
    payload = [(source.relative_to(plugin), source.read_bytes()) for source in files_under(plugin)
               if source.name != "manifest.json"]
    fingerprint = hashlib.sha256()
    for path, contents in payload:
        fingerprint.update(os.fsencode(path) + b"\0" + hashlib.sha256(contents).digest())
    release = Path("releases") / fingerprint.hexdigest()[:16]
    destination = config / "omarchy/plugins" / PLUGIN
    for path, contents in payload:
        yield destination / release / path, contents, 0o644
    manifest["entryPoints"] = {kind: (release / path).as_posix()
                               for kind, path in manifest["entryPoints"].items()}
    yield destination / "manifest.json", (json.dumps(manifest, indent=2) + "\n").encode(), 0o644


def manifest_release(manifest):
    """The releases/<id> folder a plugin manifest points at, if any."""
    for entry in (manifest.get("entryPoints") or {}).values():
        parts = Path(entry).parts
        if len(parts) > 2 and parts[0] == "releases":
            return Path(*parts[:2])
    return None


def stale_plugin_paths(destination, current, previous):
    """Folders the installed plugin no longer needs: anything but manifest.json and the
    current and previous releases (a running shell may still load the previous one)."""
    if not destination.is_dir():
        return []
    keep = {release.name for release in (current, previous) if release is not None}
    stale = []
    for child in sorted(destination.iterdir()):
        if child.name == "manifest.json" or child.is_symlink():
            continue
        if child.name == "releases" and child.is_dir():
            stale += [release for release in sorted(child.iterdir()) if release.name not in keep]
        elif child.name != "releases":
            stale.append(child)
    return stale


def same_file(path, data, mode):
    try:
        return not path.is_symlink() and path.read_bytes() == data and path.stat().st_mode & 0o777 == mode
    except FileNotFoundError:
        return False


def replace_file(path, data, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            staged = Path(output.name)
            output.write(data)
            os.fchmod(output.fileno(), mode)
        staged.replace(path)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report differences without writing files")
    parser.add_argument("--home", type=Path, help="stage an installation under a different home directory")
    parser.add_argument("--uninstall", action="store_true", help="remove everything this installer put in place")
    args = parser.parse_args()
    home = args.home.resolve() if args.home else Path.home()
    config = home / ".config" if args.home else Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    local = home / ".local"
    managed = (local / "bin", local / "share")
    inventory_file = local / "share/omarelay/installed-files.json"
    try:
        previous = json.loads(inventory_file.read_text())
    except (FileNotFoundError, ValueError):
        previous = {}
    if not isinstance(previous, dict):
        previous = {}
    if args.uninstall:
        return uninstall(previous, managed, config / "omarchy/plugins" / PLUGIN, inventory_file)
    planned = list(package(home, config))
    inventory = {str(path): hashlib.sha256(data).hexdigest() for path, data, _mode in planned
                 if any(path.is_relative_to(root) for root in managed)}
    # Keep revisioned shell assets available for instances still loading them.
    # Remove an obsolete user-local file only if it is still our original copy.
    obsolete = []
    for name in previous.keys() - inventory.keys():
        path = Path(name)
        if path.is_symlink() or not any(path.resolve().is_relative_to(root.resolve()) for root in managed):
            continue
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == previous[name]:
            obsolete.append(path)
    destination = config / "omarchy/plugins" / PLUGIN
    try:
        installed_manifest = json.loads((destination / "manifest.json").read_text())
    except (FileNotFoundError, ValueError):
        installed_manifest = {}
    planned_manifest = next(json.loads(data) for path, data, _mode in planned
                            if path == destination / "manifest.json")
    current_release = manifest_release(planned_manifest)
    previous_release = manifest_release(installed_manifest)
    if previous_release == current_release:
        previous_release = None
    inventory_data = (json.dumps(inventory, indent=2, sort_keys=True) + "\n").encode()
    changed = 0
    for path, data, mode in planned:
        if same_file(path, data, mode):
            continue
        changed += 1
        if args.check:
            print(f"Differs: {path}")
        else:
            replace_file(path, data, mode)
    for path in obsolete:
        changed += 1
        if args.check:
            print(f"Obsolete: {path}")
        else:
            path.unlink(missing_ok=True)
    for path in stale_plugin_paths(destination, current_release, previous_release):
        changed += 1
        if args.check:
            print(f"Obsolete: {path}")
        else:
            shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    if not same_file(inventory_file, inventory_data, 0o600):
        changed += 1
        if args.check:
            print(f"Differs: {inventory_file}")
        else:
            replace_file(inventory_file, inventory_data, 0o600)
    if args.check and changed:
        return 1
    print(f"OmaRelay is up to date ({changed} files installed).")
    return 0


def uninstall(previous, managed, plugin, inventory_file):
    """Remove the installed files listed in the inventory (only inside ~/.local/bin and
    ~/.local/share), the shell plugin, and the inventory itself. The checkout stays."""
    removed = 0
    for name in previous:
        path = Path(name)
        if path.is_symlink() or not path.is_file():
            continue
        if any(path.resolve().is_relative_to(root.resolve()) for root in managed):
            path.unlink()
            removed += 1
    pointer = inventory_file.parent / "source-checkout"
    pointer.unlink(missing_ok=True)
    inventory_file.unlink(missing_ok=True)
    try:
        inventory_file.parent.rmdir()
    except OSError:
        pass
    if plugin.is_dir() and not plugin.is_symlink():
        shutil.rmtree(plugin)
        removed += 1
    print(f"OmaRelay removed ({removed} files and folders). Its checkout and its history database are left alone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
