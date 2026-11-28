"""Accelerator strings: comparing them, and parsing what the user types. No GTK."""

from __future__ import annotations

import re
from typing import Callable, Optional

# Modifier tokens inside <...> of a GTK accelerator, for comparison.
_ACCEL_MODS = {
    "super": "Super", "primary": "Control", "control": "Control", "ctrl": "Control",
    "alt": "Alt", "mod1": "Alt", "shift": "Shift",
}
_COMPARE_ORDER = ["Super", "Control", "Alt", "Shift"]

# Words the user may type for modifiers.
_TYPED_MODS = {
    "super": "Super", "win": "Super", "windows": "Super", "meta": "Super",
    "ctrl": "Control", "control": "Control", "primary": "Control",
    "alt": "Alt", "shift": "Shift",
}
_GTK_ORDER = ["Shift", "Control", "Alt", "Super"]  # order Gtk.accelerator_name uses

_SYMBOLS = {
    "-": "minus", "=": "equal", ".": "period", ",": "comma", "/": "slash", "+": "plus",
    ";": "semicolon", "'": "apostrophe", "`": "grave", "[": "bracketleft",
    "]": "bracketright", "\\": "backslash",
}
_WORDS = {
    "left": "Left", "right": "Right", "up": "Up", "down": "Down",
    "enter": "Return", "return": "Return", "esc": "Escape", "escape": "Escape",
    "tab": "Tab", "space": "space", "home": "Home", "end": "End",
    "pageup": "Page_Up", "pgup": "Page_Up", "pagedown": "Page_Down", "pgdn": "Page_Down",
    "delete": "Delete", "del": "Delete", "backspace": "BackSpace", "insert": "Insert",
    "print": "Print",
}
_FKEY = re.compile(r"f([1-9]|1[0-2])")


def normalize(accel: str) -> str:
    """Canonical form for comparing: `<Primary><Shift>D` == `<Shift><Control>d`."""
    mods: list[str] = []
    rest = accel.strip()
    while rest.startswith("<"):
        end = rest.find(">")
        if end == -1:
            break
        token = rest[1:end].lower()
        rest = rest[end + 1:]
        name = _ACCEL_MODS.get(token, token.capitalize())
        if name not in mods:
            mods.append(name)
    if not rest:
        return ""
    mods.sort(key=lambda m: (_COMPARE_ORDER.index(m) if m in _COMPARE_ORDER else len(_COMPARE_ORDER), m))
    return "".join(f"<{m}>" for m in mods) + rest.lower()


_BARE_OK = re.compile(r"f([1-9]|1[0-9]|2[0-4])|xf86.*|print|pause|scroll_lock|menu")


def is_bindable(accel: str) -> bool:
    """Safe to bind: has Super/Control/Alt, or is a key that isn't typed (F-keys, media keys, Print...)."""
    norm = normalize(accel)
    if not norm:
        return False
    mods, _, key = norm.rpartition(">")
    if any(m in mods for m in ("<Super", "<Control", "<Alt")):
        return True
    return _BARE_OK.fullmatch(key.lower()) is not None


def _key_name(token: str, is_valid_key: Optional[Callable[[str], bool]]) -> Optional[str]:
    if token in _SYMBOLS:
        return _SYMBOLS[token]
    low = token.lower()
    if low in _WORDS:
        return _WORDS[low]
    match = _FKEY.fullmatch(low)
    if match:
        return f"F{match.group(1)}"
    if len(token) == 1 and token.isalnum():
        return low
    if is_valid_key is not None and is_valid_key(token):
        return token
    return None


def parse_typed(text: str, is_valid_key: Optional[Callable[[str], bool]] = None) -> Optional[str]:
    """`super+shift+left` -> `<Shift><Super>Left`; None if it isn't one key combo."""
    text = text.strip()
    if not text:
        return None
    if text.endswith("+"):  # trailing + is the plus key: `super++`
        tokens = [t.strip() for t in text[:-1].split("+")]
        if tokens[-1] != "":
            return None
        tokens[-1] = "+"
    else:
        tokens = [t.strip() for t in text.split("+")]
    if any(t == "" for t in tokens):
        return None
    *mod_tokens, key_token = tokens
    mods: list[str] = []
    for token in mod_tokens:
        name = _TYPED_MODS.get(token.lower())
        if name is None:
            return None
        if name not in mods:
            mods.append(name)
    if key_token.lower() in _TYPED_MODS:
        return None
    key = _key_name(key_token, is_valid_key)
    if key is None:
        return None
    mods.sort(key=_GTK_ORDER.index)
    result = "".join(f"<{m}>" for m in mods) + key
    return result if is_bindable(result) else None
