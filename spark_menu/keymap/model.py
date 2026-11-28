"""Shortcut entries ready for display: readable keys, groups, search."""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Optional

from .catalog import GROUP_ORDER, describe
from .conflicts import mark_conflicts
from .locks import SNAPSHOT_FILE, Borrowed, lock_reason, read_borrowed
from .sources import STATE_FILE, Raw, Runner, gsettings_runner, read_all, tiling_active

_MODIFIERS = {
    "super": "SUPER", "primary": "CTRL", "control": "CTRL", "ctrl": "CTRL",
    "alt": "ALT", "shift": "SHIFT", "meta": "META", "hyper": "HYPER",
}
_MOD_ORDER = ["SUPER", "CTRL", "ALT", "SHIFT", "META", "HYPER"]

_KEY_NAMES = {
    "Left": "←", "Right": "→", "Up": "↑", "Down": "↓",
    "Return": "RETURN", "Tab": "TAB", "space": "SPACE", "Escape": "ESC",
    "Page_Up": "PAGE UP", "Page_Down": "PAGE DOWN", "Home": "HOME", "End": "END",
    "Delete": "DELETE", "BackSpace": "BACKSPACE", "Insert": "INSERT", "Print": "PRINT",
    "minus": "-", "equal": "=", "plus": "+", "period": ".", "Period": ".", "comma": ",",
    "slash": "/", "backslash": "\\", "semicolon": ";", "apostrophe": "'",
    "grave": "`", "Above_Tab": "`", "bracketleft": "[", "bracketright": "]",
    "XF86AudioRaiseVolume": "VOLUME UP", "XF86AudioLowerVolume": "VOLUME DOWN",
    "XF86AudioMute": "MUTE", "XF86AudioMicMute": "MIC MUTE", "XF86AudioPlay": "PLAY",
    "XF86AudioPause": "PAUSE", "XF86AudioStop": "STOP", "XF86AudioNext": "NEXT TRACK",
    "XF86AudioPrev": "PREVIOUS TRACK", "XF86MonBrightnessUp": "BRIGHTNESS UP",
    "XF86MonBrightnessDown": "BRIGHTNESS DOWN", "XF86Calculator": "CALCULATOR",
    "XF86WWW": "WWW", "XF86Mail": "MAIL", "XF86Search": "SEARCH", "XF86Explorer": "FILES",
    "XF86PowerOff": "POWER", "XF86Eject": "EJECT", "XF86ScreenSaver": "LOCK",
    "XF86Keyboard": "KEYBOARD",
}


@dataclass(frozen=True)
class Entry:
    description: str
    group: str
    accels: tuple[str, ...]
    display: tuple[str, ...]
    source: str
    key: str
    active: bool = True
    schema: str = ""
    lock: Optional[str] = None          # why it can't be edited now; None = editable
    clashes: tuple[str, ...] = ()       # descriptions of shortcuts sharing a combo
    name: Optional[str] = None          # custom shortcuts only
    command: Optional[str] = None       # custom shortcuts only

    @property
    def ident(self) -> tuple[str, str, str]:
        return (self.source, self.schema, self.key)

    @property
    def unassigned(self) -> bool:
        return not self.accels

    @property
    def editable(self) -> bool:
        return self.lock is None


def accel_to_display(accel: str) -> str:
    mods: list[str] = []
    rest = accel
    while rest.startswith("<"):
        end = rest.find(">")
        if end == -1:
            break
        token = rest[1:end]
        rest = rest[end + 1:]
        name = _MODIFIERS.get(token.lower(), token.upper())
        if name not in mods:
            mods.append(name)
    mods.sort(key=lambda m: _MOD_ORDER.index(m) if m in _MOD_ORDER else len(_MOD_ORDER))
    if rest in _KEY_NAMES:
        key = _KEY_NAMES[rest]
    elif len(rest) == 1:
        key = rest.upper()
    else:
        key = rest
    return " + ".join([*mods, key])


def restore_pending(state_file: str = STATE_FILE) -> bool:
    """omarchy-tiling's `off` will restore its snapshot (marker file exists), whether or not Forge is enabled."""
    return os.path.exists(state_file)


def build_entries(raws: list[Raw], tiling_on: bool, borrowed: Borrowed = frozenset(),
                  locks_on: Optional[bool] = None) -> list[Entry]:
    """locks_on: lock the borrowed GNOME keys (defaults to tiling_on); tiling_on only drives Forge's `active`."""
    if locks_on is None:
        locks_on = tiling_on
    entries = []
    for raw in raws:
        description, group = describe(raw.source, raw.key, raw.name)
        entries.append(Entry(
            description=description,
            group=group,
            accels=raw.accels,
            display=tuple(accel_to_display(a) for a in raw.accels),
            source=raw.source,
            key=raw.key,
            active=tiling_on or raw.source != "forge",
            schema=raw.schema,
            lock=lock_reason(raw.source, raw.schema, raw.key, locks_on, borrowed),
            name=raw.name,
            command=raw.command,
        ))
    entries.sort(key=lambda e: (GROUP_ORDER.index(e.group), e.description.lower()))
    return mark_conflicts(entries)


def assigned(entries: list[Entry]) -> list[Entry]:
    return [e for e in entries if not e.unassigned]


def _haystack(entry: Entry) -> str:
    return " ".join([entry.description, *entry.display]).lower()


def filter_entries(entries: list[Entry], query: str) -> list[Entry]:
    terms = query.lower().split()
    if not terms:
        return list(entries)
    return [e for e in entries if all(t in _haystack(e) for t in terms)]


def group_entries(entries: list[Entry]) -> list[tuple[str, list[Entry]]]:
    grouped = {name: [] for name in GROUP_ORDER}
    for entry in entries:
        grouped[entry.group].append(entry)
    return [(name, items) for name, items in grouped.items() if items]


def load(run: Runner = gsettings_runner, state_file: str = STATE_FILE,
         snapshot_file: str = SNAPSHOT_FILE) -> tuple[list[Entry], list[str], bool]:
    raws, notes = read_all(run)
    tiling_on = tiling_active(run, state_file)
    pending = restore_pending(state_file)
    borrowed = read_borrowed(snapshot_file) if pending else frozenset()
    return build_entries(raws, tiling_on, borrowed, locks_on=pending), notes, tiling_on
