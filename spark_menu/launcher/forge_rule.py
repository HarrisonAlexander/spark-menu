"""Keep Forge from tiling the launcher: a float override in Forge's window config. No GTK, no Gio.

Forge reads ~/.config/forge/config/windows.json, creating it from the copy in
the extension the first time. We add {"wmClass": "dev.spark.Launcher", "mode": "float"}.
"""

from __future__ import annotations

import json
import os
import shutil
import sys

LAUNCHER_WM_CLASS = "dev.spark.Launcher"
USER_WINDOWS = os.path.expanduser("~/.config/forge/config/windows.json")
DEFAULT_WINDOWS = os.path.expanduser(
    "~/.local/share/gnome-shell/extensions/forge@jmmaranan.com/config/windows.json")


def _load(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def ensure_float_rule(user_path: str = USER_WINDOWS, default_path: str = DEFAULT_WINDOWS,
                      wm_class: str = LAUNCHER_WM_CLASS) -> bool:
    """Add the float override if missing. Returns True if the user file was written."""
    existed = os.path.exists(user_path)
    data = _load(user_path) if existed else _load(default_path)
    if not isinstance(data, dict):
        data = {}
    overrides = data.setdefault("overrides", [])
    rule = {"wmClass": wm_class, "mode": "float"}
    if any(isinstance(o, dict) and o.get("wmClass") == wm_class and o.get("mode") == "float"
           and "wmTitle" not in o for o in overrides):
        return False
    overrides.append(rule)
    os.makedirs(os.path.dirname(user_path) or ".", exist_ok=True)
    backup = user_path + ".pre-spark-menu"
    if existed and not os.path.exists(backup):
        shutil.copy2(user_path, backup)
    tmp = user_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, user_path)
    return True


if __name__ == "__main__":
    changed = ensure_float_rule()
    print(f"Forge float rule for {LAUNCHER_WM_CLASS}: {'added to' if changed else 'already in'} {USER_WINDOWS}")
    sys.exit(0)
