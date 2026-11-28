"""Which shortcuts the manager must not change, and why. No GTK.

omarchy-tiling owns the Forge keys, its terminal shortcut, and (while tiling is
ON) every GNOME key listed in its snapshot file; `off` would undo edits to them.
"""

from __future__ import annotations

import os
from typing import Optional

SNAPSHOT_FILE = os.path.expanduser("~/.local/state/omarchy-tiling/gnome-settings.snapshot")
TILING_TERMINAL_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/omarchy-terminal/"
GNOME_SOURCES = frozenset({"wm", "shell", "mutter", "media"})

FORGE_LOCK = "Tiling key — managed by omarchy-tiling"
DOCK_LOCK = "Set by Ubuntu Dock"
TERMINAL_LOCK = "Set by tiling"
BORROWED_LOCK = "Set by tiling — turn tiling off to edit"
ADD_DELETE_LOCK = "Turn tiling off to add or delete shortcuts"

Borrowed = Optional[frozenset]


def read_borrowed(path: str = SNAPSHOT_FILE) -> Borrowed:
    """(schema, key) pairs in omarchy-tiling's snapshot; None if it can't be read."""
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    pairs = set()
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) < 2 or not parts[0] or parts[0] == "_extension":
            continue
        pairs.add((parts[0], parts[1]))
    return frozenset(pairs)


def lock_reason(source: str, schema: str, key: str, tiling_on: bool, borrowed: Borrowed) -> Optional[str]:
    """Why this shortcut can't be edited now, or None if it can. borrowed=None means 'all GNOME keys'."""
    if source == "forge":
        return FORGE_LOCK
    if source == "dock":
        return DOCK_LOCK
    if source == "custom" and key == TILING_TERMINAL_PATH:
        return TERMINAL_LOCK
    if tiling_on and source in GNOME_SOURCES and (borrowed is None or (schema, key) in borrowed):
        return BORROWED_LOCK
    return None
