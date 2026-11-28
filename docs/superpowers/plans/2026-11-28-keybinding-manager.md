# Keybinding Manager (Spark Menu v2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the `SUPER+K` window editable: rebind/clear/reset GNOME shortcuts, add/edit/delete custom shortcuts, flag and resolve clashes, never fighting `omarchy-tiling`.

**Architecture:** New GTK-free modules in `spark_menu/keymap/` (`accel`, `locks`, `conflicts`, `writer`) carry all logic and are unit-tested with fake gsettings runners. `spark_menu/app/editor.py` adds the dialogs; `window.py` wires rows, toggles, and the save flow.

**Tech Stack:** Python 3.12, PyGObject, GTK 4.14, libadwaita 1.5 (`Adw.Dialog`, `Adw.AlertDialog`, `Adw.EntryRow`, `Adw.ToastOverlay`), gsettings CLI, pytest 7.4.

Spec: `docs/superpowers/specs/2026-11-28-keybinding-manager-design.md`.

## Global Constraints

- `spark_menu/keymap/` imports no GTK. `app/` depends on `keymap/`, never the reverse.
- `omarchy-tiling` is not modified. spark-menu only reads `~/.local/state/omarchy-tiling/active` and `~/.local/state/omarchy-tiling/gnome-settings.snapshot`.
- Lock texts (exact): `Tiling key — managed by omarchy-tiling`, `Set by Ubuntu Dock`, `Set by tiling`, `Set by tiling — turn tiling off to edit`, `Turn tiling off to add or delete shortcuts`.
- Tiling terminal shortcut path: `/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/omarchy-terminal/`.
- New custom shortcuts live at `/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/customN/`, lowest unused N from 0.
- Every gsettings `set` is followed by a `get` read-back; mismatch or failure raises `WriteError`.
- Nothing is added to autostart. No real gsettings writes in tests.
- Run tests with `python3 -m pytest -q` from the repo root. The whole suite must pass after every task.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## File Structure

| File | Responsibility |
|---|---|
| `spark_menu/keymap/accel.py` (new) | `normalize`, `parse_typed` |
| `spark_menu/keymap/locks.py` (new) | snapshot reading, `lock_reason`, lock texts |
| `spark_menu/keymap/conflicts.py` (new) | `Clash`, `SaveCheck`, `check`, `check_all`, `find_conflicts`, `mark_conflicts` |
| `spark_menu/keymap/writer.py` (new) | `Writer`, `WriteError`, GVariant quoting |
| `spark_menu/keymap/sources.py` | `Raw.schema` |
| `spark_menu/keymap/model.py` | `Entry` new fields; keep unassigned; locks; clashes; `assigned()` |
| `spark_menu/cli.py` | print only assigned entries |
| `spark_menu/app/editor.py` (new) | `ComboEditor`, `EditDialog`, `AddDialog`, key capture |
| `spark_menu/app/window.py` | rows, badges, toggles, Add, save flow, toasts |
| `tests/fakes.py` | `FakeGSettings` |
| `tests/test_accel.py`, `test_locks.py`, `test_conflicts.py`, `test_writer.py` (new) | unit tests |

---

### Task 1: Accelerator normalising and typed parsing

**Files:**
- Create: `spark_menu/keymap/accel.py`
- Test: `tests/test_accel.py`

**Interfaces:**
- Produces: `normalize(accel: str) -> str`; `parse_typed(text: str, is_valid_key: Optional[Callable[[str], bool]] = None) -> Optional[str]`.

- [ ] **Step 1: Write the failing test** — `tests/test_accel.py`:

```python
from spark_menu.keymap.accel import normalize, parse_typed


def test_normalize_equivalences():
    assert normalize("<Primary><Shift>d") == normalize("<Shift><Control>D")
    assert normalize("<Super>w") == normalize("<super>W")
    assert normalize("<Shift><Super>Left") == "<Super><Shift>left"
    assert normalize("<Control><Alt>t") == "<Control><Alt>t"
    assert normalize("<Super><Super>k") == "<Super>k"
    assert normalize("XF86AudioMute") == "xf86audiomute"
    assert normalize("") == ""
    assert normalize("<Super>w") != normalize("<Super><Shift>w")


def test_parse_typed_good():
    cases = {
        "super+w": "<Super>w",
        "Super + Shift + Left": "<Shift><Super>Left",
        "ctrl+alt+t": "<Control><Alt>t",
        "win+.": "<Super>period",
        "super+-": "<Super>minus",
        "super+=": "<Super>equal",
        "super++": "<Super>plus",
        "super+enter": "<Super>Return",
        "alt+F4": "<Alt>F4",
        "super+f12": "<Super>F12",
        "super+1": "<Super>1",
        "primary+shift+d": "<Shift><Control>d",
        "super+space": "<Super>space",
        "shift+super+shift+x": "<Shift><Super>x",
    }
    for text, expected in cases.items():
        assert parse_typed(text) == expected, text


def test_parse_typed_bad():
    for text in ["", "   ", "super", "super+shift", "super+w+e", "super++w", "super+w+",
                 "foo+w", "super+notakey"]:
        assert parse_typed(text) is None, text


def test_parse_typed_uses_validator_for_other_names():
    assert parse_typed("super+XF86AudioMute", is_valid_key=lambda k: k == "XF86AudioMute") == "<Super>XF86AudioMute"
    assert parse_typed("super+XF86AudioMute") is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_accel.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'spark_menu.keymap.accel'`

- [ ] **Step 3: Implement** — `spark_menu/keymap/accel.py`:

```python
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
    return "".join(f"<{m}>" for m in mods) + key
```

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest -q`
Expected: all pass (29 old + 4 new).

- [ ] **Step 5: Commit**

```bash
git add spark_menu/keymap/accel.py tests/test_accel.py
git commit -m "Add accelerator normalising and typed-combo parsing

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Locks, schemas on entries, unassigned entries

**Files:**
- Create: `spark_menu/keymap/locks.py`, `tests/test_locks.py`
- Modify: `spark_menu/keymap/sources.py` (Raw + read_all), `spark_menu/keymap/model.py` (Entry, build_entries, assigned, load), `spark_menu/cli.py` (print_cheatsheet), `spark_menu/app/window.py` (`_render` filter only)
- Modify tests: `tests/test_sources.py`, `tests/test_model.py`

**Interfaces:**
- Produces:
  - `locks.SNAPSHOT_FILE: str`, `locks.TILING_TERMINAL_PATH: str`, `locks.GNOME_SOURCES: frozenset[str]`
  - `locks.FORGE_LOCK`, `DOCK_LOCK`, `TERMINAL_LOCK`, `BORROWED_LOCK`, `ADD_DELETE_LOCK` (str constants)
  - `locks.read_borrowed(path: str = SNAPSHOT_FILE) -> Optional[frozenset[tuple[str, str]]]` (None = missing/unreadable)
  - `locks.lock_reason(source, schema, key, tiling_on: bool, borrowed) -> Optional[str]`
  - `Raw(source, key, accels, name=None, command=None, schema="")` — custom schema is `f"{CUSTOM_SCHEMA}:{path}"`
  - `Entry(..., active=True, schema="", lock=None, clashes=(), name=None, command=None)` with properties `ident -> (source, schema, key)`, `unassigned -> bool`, `editable -> bool`
  - `build_entries(raws, tiling_on, borrowed=frozenset()) -> list[Entry]` (keeps unassigned)
  - `assigned(entries) -> list[Entry]`
  - `load(run=gsettings_runner, state_file=STATE_FILE, snapshot_file=SNAPSHOT_FILE) -> (entries, notes, tiling_on)`

- [ ] **Step 1: Write the failing tests**

`tests/test_locks.py`:

```python
from spark_menu.keymap.locks import (
    BORROWED_LOCK, DOCK_LOCK, FORGE_LOCK, TERMINAL_LOCK, TILING_TERMINAL_PATH, lock_reason, read_borrowed,
)
from spark_menu.keymap.sources import CUSTOM_SCHEMA, DOCK_SCHEMA, MEDIA_SCHEMA

WM = "org.gnome.desktop.wm.keybindings"
SHELL = "org.gnome.shell.keybindings"
MUTTER = "org.gnome.mutter.keybindings"
FORGE = "org.gnome.shell.extensions.forge.keybindings"
VOX = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/voxtype/"


def test_read_borrowed(tmp_path):
    snap = tmp_path / "snap"
    snap.write_text(
        f"{WM}\tclose\t['<Alt>F4']\n"
        "org.gnome.mutter\tdynamic-workspaces\ttrue\n"
        "_extension\ttiling-assistant@ubuntu.com\ton\n"
    )
    assert read_borrowed(str(snap)) == frozenset({(WM, "close"), ("org.gnome.mutter", "dynamic-workspaces")})


def test_read_borrowed_missing(tmp_path):
    assert read_borrowed(str(tmp_path / "nope")) is None


def test_lock_rules_tiling_off():
    b = frozenset({(WM, "close")})
    assert lock_reason("forge", FORGE, "window-swap-left", False, b) == FORGE_LOCK
    assert lock_reason("dock", DOCK_SCHEMA, "app-hotkey-1", False, b) == DOCK_LOCK
    term = f"{CUSTOM_SCHEMA}:{TILING_TERMINAL_PATH}"
    assert lock_reason("custom", term, TILING_TERMINAL_PATH, False, b) == TERMINAL_LOCK
    assert lock_reason("wm", WM, "close", False, b) is None
    assert lock_reason("custom", f"{CUSTOM_SCHEMA}:{VOX}", VOX, False, b) is None


def test_lock_rules_tiling_on():
    b = frozenset({(WM, "close"), (MEDIA_SCHEMA, "screensaver")})
    assert lock_reason("wm", WM, "close", True, b) == BORROWED_LOCK
    assert lock_reason("media", MEDIA_SCHEMA, "screensaver", True, b) == BORROWED_LOCK
    assert lock_reason("wm", WM, "begin-move", True, b) is None
    assert lock_reason("custom", f"{CUSTOM_SCHEMA}:{VOX}", VOX, True, b) is None
    assert lock_reason("forge", FORGE, "window-swap-left", True, b) == FORGE_LOCK


def test_missing_snapshot_locks_all_gnome_keys_when_on():
    for source, schema in [("wm", WM), ("shell", SHELL), ("mutter", MUTTER), ("media", MEDIA_SCHEMA)]:
        assert lock_reason(source, schema, "anything", True, None) == BORROWED_LOCK
    assert lock_reason("custom", f"{CUSTOM_SCHEMA}:{VOX}", VOX, True, None) is None
    assert lock_reason("wm", WM, "close", False, None) is None
```

In `tests/test_model.py`, change the import line to:

```python
from spark_menu.keymap.locks import BORROWED_LOCK, FORGE_LOCK
from spark_menu.keymap.model import (
    Entry, accel_to_display, assigned, build_entries, filter_entries, group_entries, load,
)
```

Replace `test_build_entries_drops_empty_and_keeps_multi_combo` with:

```python
def test_build_entries_keeps_unassigned_and_multi_combo():
    raws = [
        Raw("wm", "close", ("<Super>w", "<Alt>F4")),
        Raw("wm", "minimize", ()),
    ]
    entries = {e.key: e for e in build_entries(raws, tiling_on=True)}
    assert entries["close"].description == "Close window"
    assert entries["close"].display == ("SUPER + W", "ALT + F4")
    assert entries["close"].group == "Windows"
    assert entries["close"].unassigned is False
    assert entries["minimize"].unassigned is True
    assert entries["minimize"].display == ()
    assert [e.key for e in assigned(list(entries.values()))] == ["close"]
```

Append:

```python
WM = "org.gnome.desktop.wm.keybindings"
FORGE = "org.gnome.shell.extensions.forge.keybindings"


def test_build_entries_sets_schema_lock_and_ident():
    raws = [
        Raw("wm", "close", ("<Super>w",), schema=WM),
        Raw("forge", "window-swap-left", ("<Shift><Super>Left",), schema=FORGE),
        Raw("custom", "/p/vox/", ("<Primary><Shift>d",), name="Vox", command="vox", schema="c:/p/vox/"),
    ]
    on = {e.key: e for e in build_entries(raws, tiling_on=True, borrowed=frozenset({(WM, "close")}))}
    assert on["close"].schema == WM
    assert on["close"].lock == BORROWED_LOCK and on["close"].editable is False
    assert on["window-swap-left"].lock == FORGE_LOCK
    assert on["/p/vox/"].lock is None and on["/p/vox/"].editable is True
    assert (on["/p/vox/"].name, on["/p/vox/"].command) == ("Vox", "vox")
    assert on["close"].ident == ("wm", WM, "close")
    off = {e.key: e for e in build_entries(raws, tiling_on=False, borrowed=frozenset({(WM, "close")}))}
    assert off["close"].lock is None


def test_load_reads_snapshot_only_when_tiling_on(tmp_path):
    table = {
        ("list-recursively", WM): f"{WM} close ['<Super>w']",
        ("get", "org.gnome.shell", "enabled-extensions"): "['forge@jmmaranan.com']",
    }
    state = tmp_path / "active"
    snap = tmp_path / "snap"
    snap.write_text(f"{WM}\tclose\t['<Alt>F4']\n")
    entries, _, tiling_on = load(fake_runner(table), str(state), str(snap))
    assert tiling_on is False and entries[0].lock is None
    state.write_text("")
    entries, _, tiling_on = load(fake_runner(table), str(state), str(snap))
    assert tiling_on is True and entries[0].lock == BORROWED_LOCK
    entries, _, _ = load(fake_runner(table), str(state), str(tmp_path / "missing"))
    assert entries[0].lock == BORROWED_LOCK
```

In `tests/test_sources.py`, the two custom `Raw(...)` equality assertions gain the schema. Replace the expected list in `test_read_all_custom_bindings` with:

```python
    assert custom == [
        Raw("custom", CUSTOM_PATH, ("<Primary><Shift>d",), name="Voxtype dictation", command="voxtype toggle",
            schema=f"{sources.CUSTOM_SCHEMA}:{CUSTOM_PATH}")
    ]
```

and in `test_custom_without_binding_warns`:

```python
    assert custom == [Raw("custom", CUSTOM_PATH, (), name="Voxtype dictation", command="voxtype toggle",
                          schema=f"{sources.CUSTOM_SCHEMA}:{CUSTOM_PATH}")]
```

Append to `tests/test_sources.py`:

```python
def test_read_all_records_schemas():
    raws, _ = read_all(fake_runner(base_table()))
    by_key = {(r.source, r.key): r for r in raws}
    assert by_key[("wm", "close")].schema == WM
    assert by_key[("shell", "toggle-overview")].schema == SHELL
    assert by_key[("media", "screensaver")].schema == MEDIA
    assert by_key[("forge", "window-focus-left")].schema == FORGE
    assert by_key[("dock", "app-hotkey-1")].schema == DOCK
    assert by_key[("custom", CUSTOM_PATH)].schema == f"{sources.CUSTOM_SCHEMA}:{CUSTOM_PATH}"
```

In `tests/test_cli.py`, append:

```python
def test_print_cheatsheet_skips_unassigned():
    entries = build_entries([Raw("wm", "close", ("<Super>w",)), Raw("wm", "minimize", ())], tiling_on=False)
    out = io.StringIO()
    print_cheatsheet(entries, [], False, out)
    assert "Close window" in out.getvalue()
    assert "Minimize" not in out.getvalue()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'spark_menu.keymap.locks'` and errors on `schema=` / `assigned`.

- [ ] **Step 3: Implement**

`spark_menu/keymap/locks.py`:

```python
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
    except OSError:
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
```

`spark_menu/keymap/sources.py` — add the field to `Raw` (last, with default):

```python
@dataclass(frozen=True)
class Raw:
    source: str
    key: str
    accels: tuple[str, ...]
    name: Optional[str] = None
    command: Optional[str] = None
    schema: str = ""
```

In `_custom`, the append becomes:

```python
        raws.append(Raw("custom", path, accels,
                        name=str(values.get("name") or path), command=str(values.get("command") or ""),
                        schema=f"{CUSTOM_SCHEMA}:{path}"))
```

In `read_all`, the plain-source append becomes `raws.append(Raw(source, key, _clean(value), schema=schema))` and the dock append becomes `raws.append(Raw("dock", key, _clean(value), schema=DOCK_SCHEMA))`.

`spark_menu/keymap/model.py` — imports:

```python
from dataclasses import dataclass
from typing import Optional

from .catalog import GROUP_ORDER, describe
from .locks import SNAPSHOT_FILE, Borrowed, lock_reason, read_borrowed
from .sources import STATE_FILE, Raw, Runner, gsettings_runner, read_all, tiling_active
```

Replace `Entry`:

```python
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
```

Replace `build_entries`, and add `assigned` after it:

```python
def build_entries(raws: list[Raw], tiling_on: bool, borrowed: Borrowed = frozenset()) -> list[Entry]:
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
            lock=lock_reason(raw.source, raw.schema, raw.key, tiling_on, borrowed),
            name=raw.name,
            command=raw.command,
        ))
    entries.sort(key=lambda e: (GROUP_ORDER.index(e.group), e.description.lower()))
    return entries


def assigned(entries: list[Entry]) -> list[Entry]:
    return [e for e in entries if not e.unassigned]
```

Replace `load`:

```python
def load(run: Runner = gsettings_runner, state_file: str = STATE_FILE,
         snapshot_file: str = SNAPSHOT_FILE) -> tuple[list[Entry], list[str], bool]:
    raws, notes = read_all(run)
    tiling_on = tiling_active(run, state_file)
    borrowed = read_borrowed(snapshot_file) if tiling_on else frozenset()
    return build_entries(raws, tiling_on, borrowed), notes, tiling_on
```

`spark_menu/cli.py` — import `assigned` (`from .keymap.model import Entry, assigned, group_entries, load`) and change the loop to `for name, items in group_entries(assigned(entries)):`.

`spark_menu/app/window.py` — keep the window showing only assigned rows until Task 6. Change the import to `from ..keymap.model import Entry, assigned, filter_entries, group_entries, load` and in `_render` change `shown = filter_entries(self.entries, self.search.get_text())` to `shown = filter_entries(assigned(self.entries), self.search.get_text())`.

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest -q`
Expected: all pass. Also `bin/spark-menu keys --print | head -5` prints `Tiling: OFF` and groups, no rows without keys.

- [ ] **Step 5: Commit**

```bash
git add spark_menu tests
git commit -m "Lock rules from omarchy-tiling state; keep schema and unassigned entries

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Clash detection

**Files:**
- Create: `spark_menu/keymap/conflicts.py`, `tests/test_conflicts.py`
- Modify: `spark_menu/keymap/model.py` (`build_entries` return)

**Interfaces:**
- Consumes: `accel.normalize`; `Entry` (`ident`, `accels`, `source`, `lock`, `description`, `clashes`).
- Produces:
  - `Clash(kind: str, other: Entry, accel: str)` — kind is `"forge"`, `"locked"` or `"editable"`; `accel` is the combo as the user gave it.
  - `SaveCheck(blocked: tuple[Clash, ...], warnings: tuple[Clash, ...], takeovers: tuple[Clash, ...])`
  - `check(entries, entry: Optional[Entry], accel: str) -> list[Clash]`
  - `check_all(entries, entry: Optional[Entry], accels: list[str]) -> SaveCheck` (only accels the entry doesn't already have)
  - `find_conflicts(entries) -> dict[ident, tuple[str, ...]]`; `mark_conflicts(entries) -> list[Entry]`
  - `build_entries` now returns entries with `clashes` filled.

- [ ] **Step 1: Write the failing test** — `tests/test_conflicts.py`:

```python
from spark_menu.keymap.conflicts import Clash, check, check_all, find_conflicts
from spark_menu.keymap.model import build_entries
from spark_menu.keymap.sources import CUSTOM_SCHEMA, Raw

WM = "org.gnome.desktop.wm.keybindings"
MUTTER = "org.gnome.mutter.keybindings"
FORGE = "org.gnome.shell.extensions.forge.keybindings"
VOX = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/voxtype/"


def _entries(tiling_on=False, borrowed=frozenset()):
    entries = build_entries([
        Raw("wm", "close", ("<Super>w", "<Alt>F4"), schema=WM),
        Raw("wm", "minimize", ("<Super>h",), schema=WM),
        Raw("wm", "begin-move", (), schema=WM),
        Raw("forge", "window-toggle-float", ("<Super>t",), schema=FORGE),
        Raw("forge", "window-focus-left", ("<Super>Left",), schema=FORGE),
        Raw("mutter", "toggle-tiled-left", ("<Super>Left",), schema=MUTTER),
        Raw("custom", VOX, ("<Primary><Shift>d",), name="Voxtype dictation", command="voxtype toggle",
            schema=f"{CUSTOM_SCHEMA}:{VOX}"),
        Raw("wm", "panel-run-dialog", ("<Shift><Control>D",), schema=WM),
    ], tiling_on, borrowed)
    return {e.key: e for e in entries}


def test_find_conflicts_marks_both_sides():
    e = _entries()
    assert e["toggle-tiled-left"].clashes == (e["window-focus-left"].description,)
    assert e["window-focus-left"].clashes == (e["toggle-tiled-left"].description,)
    assert e["close"].clashes == ()
    assert e["begin-move"].clashes == ()


def test_find_conflicts_compares_normalised():
    e = _entries()
    assert e[VOX].clashes == (e["panel-run-dialog"].description,)
    found = find_conflicts(list(e.values()))
    assert found[e["panel-run-dialog"].ident] == ("Voxtype dictation",)


def test_check_kinds():
    e = _entries()
    entries = list(e.values())
    assert check(entries, e["minimize"], "<super>T") == [Clash("forge", e["window-toggle-float"], "<super>T")]
    assert check(entries, e["minimize"], "<Super>w") == [Clash("editable", e["close"], "<Super>w")]
    assert check(entries, e["close"], "<Super>w") == []
    assert check(entries, None, "<Super>q") == []
    locked = _entries(tiling_on=True, borrowed=frozenset({(WM, "close")}))
    assert check(list(locked.values()), locked["minimize"], "<Super>w") == [
        Clash("locked", locked["close"], "<Super>w")]


def test_check_all_splits_and_skips_existing_combos():
    e = _entries()
    result = check_all(list(e.values()), e["minimize"], ["<Super>h", "<Super>t", "<Super>w"])
    assert result.blocked == ()
    assert result.warnings == (Clash("forge", e["window-toggle-float"], "<Super>t"),)
    assert result.takeovers == (Clash("editable", e["close"], "<Super>w"),)
    locked = _entries(tiling_on=True, borrowed=frozenset({(WM, "close")}))
    result = check_all(list(locked.values()), None, ["<Super>w"])
    assert result.blocked == (Clash("locked", locked["close"], "<Super>w"),)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_conflicts.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'spark_menu.keymap.conflicts'`

- [ ] **Step 3: Implement** — `spark_menu/keymap/conflicts.py`:

```python
"""Shortcut clashes: existing ones (for badges) and ones a change would cause. No GTK."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Optional

from .accel import normalize

if TYPE_CHECKING:
    from .model import Entry


@dataclass(frozen=True)
class Clash:
    kind: str        # "forge" (warn), "locked" (refuse) or "editable" (offer take-over)
    other: "Entry"
    accel: str       # the combo as the user gave it


@dataclass(frozen=True)
class SaveCheck:
    blocked: tuple[Clash, ...]
    warnings: tuple[Clash, ...]
    takeovers: tuple[Clash, ...]


def _combos(entry: "Entry") -> set[str]:
    return {n for n in (normalize(a) for a in entry.accels) if n}


def find_conflicts(entries: list["Entry"]) -> dict[tuple[str, str, str], tuple[str, ...]]:
    owners: dict[str, list["Entry"]] = {}
    for entry in entries:
        for combo in _combos(entry):
            owners.setdefault(combo, []).append(entry)
    found: dict[tuple[str, str, str], list[str]] = {}
    for group in owners.values():
        if len(group) < 2:
            continue
        for entry in group:
            others = found.setdefault(entry.ident, [])
            for other in group:
                if other.ident != entry.ident and other.description not in others:
                    others.append(other.description)
    return {ident: tuple(names) for ident, names in found.items()}


def mark_conflicts(entries: list["Entry"]) -> list["Entry"]:
    found = find_conflicts(entries)
    return [replace(e, clashes=found.get(e.ident, ())) for e in entries]


def check(entries: list["Entry"], entry: Optional["Entry"], accel: str) -> list[Clash]:
    """Who else uses `accel`. `entry` is the shortcut being edited (None when adding)."""
    target = normalize(accel)
    clashes = []
    for other in entries:
        if entry is not None and other.ident == entry.ident:
            continue
        if not target or target not in _combos(other):
            continue
        if other.source == "forge":
            kind = "forge"
        elif other.lock is not None:
            kind = "locked"
        else:
            kind = "editable"
        clashes.append(Clash(kind, other, accel))
    return clashes


def check_all(entries: list["Entry"], entry: Optional["Entry"], accels: list[str]) -> SaveCheck:
    """Clashes for the combos `entry` would gain (combos it already has are skipped)."""
    have = _combos(entry) if entry is not None else set()
    clashes = [c for a in accels if normalize(a) not in have for c in check(entries, entry, a)]
    return SaveCheck(
        blocked=tuple(c for c in clashes if c.kind == "locked"),
        warnings=tuple(c for c in clashes if c.kind == "forge"),
        takeovers=tuple(c for c in clashes if c.kind == "editable"),
    )
```

In `spark_menu/keymap/model.py` add `from .conflicts import mark_conflicts` to the imports and change the end of `build_entries` to:

```python
    entries.sort(key=lambda e: (GROUP_ORDER.index(e.group), e.description.lower()))
    return mark_conflicts(entries)
```

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add spark_menu/keymap/conflicts.py spark_menu/keymap/model.py tests/test_conflicts.py
git commit -m "Detect shortcut clashes: badges and save checks

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Writer (gsettings changes with read-back)

**Files:**
- Create: `spark_menu/keymap/writer.py`, `tests/test_writer.py`
- Modify: `tests/fakes.py` (add `FakeGSettings`)

**Interfaces:**
- Consumes: `sources.CUSTOM_SCHEMA`, `sources.MEDIA_SCHEMA`, `sources.parse_value`, `sources.gsettings_runner`, `accel.normalize`, `conflicts.Clash`, `Entry`.
- Produces:
  - `WriteError(RuntimeError)`; `CUSTOM_BASE = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"`
  - `gvariant_str(s) -> str`, `gvariant_strv(items) -> str`
  - `Writer(run=gsettings_runner)` with `set_accels(entry, accels)`, `reset(entry)`, `add_custom(name, command, accel) -> str` (path), `update_custom(entry, name, command, accel)`, `delete_custom(entry)`, `take_over(clashes: list[Clash], apply: Callable[[], object])`.

- [ ] **Step 1: Write the failing test**

Append to `tests/fakes.py`:

```python
class FakeGSettings:
    """In-memory gsettings for writer tests. values: (schema, key) -> text as `gsettings get` prints it.

    fail:   (schema, key) pairs whose `set` fails (returns None).
    ignore: (schema, key) pairs whose `set` "succeeds" but doesn't stick (read-back mismatch).
    """

    def __init__(self, values=None, fail=(), ignore=()):
        self.values = dict(values or {})
        self.fail = set(fail)
        self.ignore = set(ignore)
        self.calls = []

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        op = args[0]
        if op == "get":
            return self.values.get((args[1], args[2]))
        if op == "set":
            key = (args[1], args[2])
            if key in self.fail:
                return None
            if key not in self.ignore:
                self.values[key] = args[3]
            return ""
        if op == "reset":
            self.values.pop((args[1], args[2]), None)
            return ""
        if op == "reset-recursively":
            for key in [k for k in self.values if k[0] == args[1]]:
                del self.values[key]
            return ""
        return None
```

`tests/test_writer.py`:

```python
import pytest

from spark_menu.keymap.conflicts import Clash
from spark_menu.keymap.model import build_entries
from spark_menu.keymap.sources import CUSTOM_SCHEMA, MEDIA_SCHEMA, Raw
from spark_menu.keymap.writer import CUSTOM_BASE, WriteError, Writer, gvariant_str, gvariant_strv
from tests.fakes import FakeGSettings

WM = "org.gnome.desktop.wm.keybindings"
VOX = f"{CUSTOM_BASE}voxtype/"
VOX_SCHEMA = f"{CUSTOM_SCHEMA}:{VOX}"


def entry(raw):
    return build_entries([raw], tiling_on=False)[0]


def close_entry():
    return entry(Raw("wm", "close", ("<Super>w", "<Alt>F4"), schema=WM))


def vox_entry():
    return entry(Raw("custom", VOX, ("<Primary><Shift>d",), name="Vox", command="vox", schema=VOX_SCHEMA))


def test_gvariant_quoting():
    assert gvariant_str("plain") == "'plain'"
    assert gvariant_str("it's \\ ok") == "'it\\'s \\\\ ok'"
    assert gvariant_strv(["<Super>w", "<Alt>F4"]) == "['<Super>w', '<Alt>F4']"
    assert gvariant_strv([]) == "@as []"


def test_set_accels_gnome():
    fake = FakeGSettings({(WM, "close"): "['<Super>w', '<Alt>F4']"})
    Writer(fake).set_accels(close_entry(), ["<Super>q"])
    assert ["set", WM, "close", "['<Super>q']"] in fake.calls
    assert ["get", WM, "close"] in fake.calls
    Writer(fake).set_accels(close_entry(), [])
    assert fake.values[(WM, "close")] == "@as []"


def test_set_accels_custom():
    fake = FakeGSettings({(VOX_SCHEMA, "binding"): "'<Primary><Shift>d'"})
    Writer(fake).set_accels(vox_entry(), ["<Super>e"])
    assert fake.values[(VOX_SCHEMA, "binding")] == "'<Super>e'"
    Writer(fake).set_accels(vox_entry(), [])
    assert fake.values[(VOX_SCHEMA, "binding")] == "''"
    with pytest.raises(ValueError):
        Writer(fake).set_accels(vox_entry(), ["<Super>e", "<Super>r"])


def test_write_failure_and_readback_mismatch():
    with pytest.raises(WriteError):
        Writer(FakeGSettings({(WM, "close"): "['<Super>w']"}, fail={(WM, "close")})).set_accels(
            close_entry(), ["<Super>q"])
    with pytest.raises(WriteError):
        Writer(FakeGSettings({(WM, "close"): "['<Super>w']"}, ignore={(WM, "close")})).set_accels(
            close_entry(), ["<Super>q"])


def test_reset():
    fake = FakeGSettings({(WM, "close"): "['<Super>q']"})
    Writer(fake).reset(close_entry())
    assert fake.calls[-1] == ["reset", WM, "close"]
    with pytest.raises(ValueError):
        Writer(fake).reset(vox_entry())


def test_add_custom_picks_lowest_free_number():
    listed = f"['{CUSTOM_BASE}custom0/', '{VOX}', '{CUSTOM_BASE}custom2/']"
    fake = FakeGSettings({(MEDIA_SCHEMA, "custom-keybindings"): listed})
    path = Writer(fake).add_custom("Say hi", "notify-send 'hi'", "<Super>e")
    assert path == f"{CUSTOM_BASE}custom1/"
    schema = f"{CUSTOM_SCHEMA}:{path}"
    assert fake.values[(schema, "name")] == "'Say hi'"
    assert fake.values[(schema, "command")] == "'notify-send \\'hi\\''"
    assert fake.values[(schema, "binding")] == "'<Super>e'"
    assert fake.values[(MEDIA_SCHEMA, "custom-keybindings")] == (
        f"['{CUSTOM_BASE}custom0/', '{VOX}', '{CUSTOM_BASE}custom2/', '{CUSTOM_BASE}custom1/']")


def test_add_custom_to_empty_list():
    fake = FakeGSettings({(MEDIA_SCHEMA, "custom-keybindings"): "@as []"})
    assert Writer(fake).add_custom("A", "a", "<Super>e") == f"{CUSTOM_BASE}custom0/"


def test_add_custom_cleans_up_when_list_write_fails():
    fake = FakeGSettings({(MEDIA_SCHEMA, "custom-keybindings"): "@as []"},
                         fail={(MEDIA_SCHEMA, "custom-keybindings")})
    with pytest.raises(WriteError):
        Writer(fake).add_custom("A", "a", "<Super>e")
    schema = f"{CUSTOM_SCHEMA}:{CUSTOM_BASE}custom0/"
    assert ["reset-recursively", schema] in fake.calls
    assert not any(k[0] == schema for k in fake.values)


def test_update_custom():
    fake = FakeGSettings({(VOX_SCHEMA, "name"): "'Vox'", (VOX_SCHEMA, "command"): "'vox'",
                          (VOX_SCHEMA, "binding"): "'<Primary><Shift>d'"})
    Writer(fake).update_custom(vox_entry(), "Voice", "voxtype toggle", "<Super>v")
    assert fake.values[(VOX_SCHEMA, "name")] == "'Voice'"
    assert fake.values[(VOX_SCHEMA, "command")] == "'voxtype toggle'"
    assert fake.values[(VOX_SCHEMA, "binding")] == "'<Super>v'"


def test_delete_custom():
    other = f"{CUSTOM_BASE}custom0/"
    fake = FakeGSettings({(MEDIA_SCHEMA, "custom-keybindings"): f"['{VOX}', '{other}']",
                          (VOX_SCHEMA, "name"): "'Vox'", (VOX_SCHEMA, "binding"): "'<Primary><Shift>d'"})
    Writer(fake).delete_custom(vox_entry())
    assert fake.values[(MEDIA_SCHEMA, "custom-keybindings")] == f"['{other}']"
    assert fake.calls[-1] == ["reset-recursively", VOX_SCHEMA]
    assert (VOX_SCHEMA, "name") not in fake.values


def test_take_over_removes_combo_then_applies():
    fake = FakeGSettings({(WM, "close"): "['<Super>w', '<Alt>F4']"})
    applied = []
    Writer(fake).take_over([Clash("editable", close_entry(), "<super>W")], lambda: applied.append(1))
    assert fake.values[(WM, "close")] == "['<Alt>F4']"
    assert applied == [1]


def test_take_over_rolls_back_when_apply_fails():
    fake = FakeGSettings({(WM, "close"): "['<Super>w', '<Alt>F4']"})

    def boom():
        raise WriteError("boom")

    with pytest.raises(WriteError, match="boom"):
        Writer(fake).take_over([Clash("editable", close_entry(), "<Super>w")], boom)
    assert fake.values[(WM, "close")] == "['<Super>w', '<Alt>F4']"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_writer.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'spark_menu.keymap.writer'`

- [ ] **Step 3: Implement** — `spark_menu/keymap/writer.py`:

```python
"""Changing shortcuts with gsettings. Every set is read back. No GTK."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from .accel import normalize
from .sources import CUSTOM_SCHEMA, MEDIA_SCHEMA, Runner, gsettings_runner, parse_value

if TYPE_CHECKING:
    from .conflicts import Clash
    from .model import Entry

CUSTOM_BASE = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"


class WriteError(RuntimeError):
    pass


def gvariant_str(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def gvariant_strv(items: list[str]) -> str:
    return "[" + ", ".join(gvariant_str(i) for i in items) + "]" if items else "@as []"


class Writer:
    def __init__(self, run: Runner = gsettings_runner):
        self.run = run

    def _call(self, *args: str) -> str:
        out = self.run(list(args))
        if out is None:
            raise WriteError("gsettings " + " ".join(args[:3]) + " failed")
        return out

    def _set(self, schema: str, key: str, text: str, expected: object) -> None:
        self._call("set", schema, key, text)
        got = self.run(["get", schema, key])
        if got is None or parse_value(got) != expected:
            raise WriteError(f"{key} did not save (read back {got!r})")

    def _custom_list(self) -> list[str]:
        out = self.run(["get", MEDIA_SCHEMA, "custom-keybindings"])
        if out is None:
            raise WriteError("could not read the custom shortcut list")
        value = parse_value(out)
        return [p for p in value if isinstance(p, str)] if isinstance(value, list) else []

    def _set_list(self, paths: list[str]) -> None:
        self._set(MEDIA_SCHEMA, "custom-keybindings", gvariant_strv(paths), paths)

    def set_accels(self, entry: "Entry", accels: list[str]) -> None:
        accels = [a for a in accels if a]
        if entry.source == "custom":
            if len(accels) > 1:
                raise ValueError("a custom shortcut holds one combo")
            value = accels[0] if accels else ""
            self._set(entry.schema, "binding", gvariant_str(value), value)
        else:
            self._set(entry.schema, entry.key, gvariant_strv(accels), accels)

    def reset(self, entry: "Entry") -> None:
        if entry.source == "custom":
            raise ValueError("custom shortcuts have no default")
        self._call("reset", entry.schema, entry.key)

    def add_custom(self, name: str, command: str, accel: str) -> str:
        paths = self._custom_list()
        n = 0
        while f"{CUSTOM_BASE}custom{n}/" in paths:
            n += 1
        path = f"{CUSTOM_BASE}custom{n}/"
        schema = f"{CUSTOM_SCHEMA}:{path}"
        try:
            self._set(schema, "name", gvariant_str(name), name)
            self._set(schema, "command", gvariant_str(command), command)
            self._set(schema, "binding", gvariant_str(accel), accel)
            self._set_list(paths + [path])
        except WriteError:
            self.run(["reset-recursively", schema])
            raise
        return path

    def update_custom(self, entry: "Entry", name: str, command: str, accel: str) -> None:
        self._set(entry.schema, "name", gvariant_str(name), name)
        self._set(entry.schema, "command", gvariant_str(command), command)
        self._set(entry.schema, "binding", gvariant_str(accel), accel)

    def delete_custom(self, entry: "Entry") -> None:
        self._set_list([p for p in self._custom_list() if p != entry.key])
        self._call("reset-recursively", entry.schema)

    def take_over(self, clashes: list["Clash"], apply: Callable[[], object]) -> None:
        """Remove each clashing combo from its owner, then apply(); undo the removals if that fails."""
        removals: dict = {}
        for clash in clashes:
            _owner, drop = removals.setdefault(clash.other.ident, (clash.other, set()))
            drop.add(normalize(clash.accel))
        done = []
        try:
            for owner, drop in removals.values():
                self.set_accels(owner, [a for a in owner.accels if normalize(a) not in drop])
                done.append(owner)
            apply()
        except WriteError:
            for owner in reversed(done):
                try:
                    self.set_accels(owner, list(owner.accels))
                except WriteError:
                    pass
            raise
```

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add spark_menu/keymap/writer.py tests/fakes.py tests/test_writer.py
git commit -m "Add gsettings writer with read-back, custom shortcuts and take-over rollback

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Edit and Add dialogs

**Files:**
- Create: `spark_menu/app/editor.py`

**Interfaces:**
- Consumes: `accel.normalize`, `accel.parse_typed`; `conflicts.check_all`, `conflicts.SaveCheck`; `locks.ADD_DELETE_LOCK`; `model.Entry`, `model.accel_to_display`.
- Produces (used by Task 6):
  - `EditDialog(entry: Entry, entries: list[Entry], tiling_on: bool, on_save, on_reset, on_delete)` — `on_save(dialog, entry, accels: list[str], name: Optional[str], command: Optional[str])`, `on_reset(dialog, entry)`, `on_delete(dialog, entry)`.
  - `AddDialog(entries: list[Entry], on_save)` — `on_save(dialog, name: str, command: str, accel: str)`.
  - Both have `handle_capture_key(keyval: int, keycode: int, state: Gdk.ModifierType) -> bool`, called by the window's capture-phase key controller (Task 6) so key capture runs before any other shortcut handling.
  - The dialogs never write settings; callbacks do. The window closes them with `force_close()`.

This task is GTK code; it has no unit tests. Verify by import and a smoke run.

- [ ] **Step 1: Write** `spark_menu/app/editor.py`:

```python
"""Dialogs for changing shortcuts: edit, add, and the combo editor they share."""

from __future__ import annotations

from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from ..keymap.accel import normalize, parse_typed  # noqa: E402
from ..keymap.conflicts import SaveCheck, check_all  # noqa: E402
from ..keymap.locks import ADD_DELETE_LOCK  # noqa: E402
from ..keymap.model import Entry, accel_to_display  # noqa: E402

_MODIFIER_KEYVALS = {
    Gdk.KEY_Shift_L, Gdk.KEY_Shift_R, Gdk.KEY_Control_L, Gdk.KEY_Control_R,
    Gdk.KEY_Alt_L, Gdk.KEY_Alt_R, Gdk.KEY_Super_L, Gdk.KEY_Super_R,
    Gdk.KEY_Meta_L, Gdk.KEY_Meta_R, Gdk.KEY_Hyper_L, Gdk.KEY_Hyper_R,
    Gdk.KEY_ISO_Level3_Shift, Gdk.KEY_Caps_Lock, Gdk.KEY_Num_Lock,
}
_MOD_MASK = (Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.CONTROL_MASK
             | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK)


def gtk_key_valid(name: str) -> bool:
    ok, key, _mods = Gtk.accelerator_parse(name)
    return bool(ok) and key != 0


def accel_from_key(display: Gdk.Display, keyval: int, keycode: int, state: Gdk.ModifierType) -> Optional[str]:
    """GTK accelerator for a key press; None for a bare modifier. Shift+1 stays `<Shift>1`, not `!`."""
    if keyval in _MODIFIER_KEYVALS:
        return None
    ok, base, *_ = display.translate_key(keycode, Gdk.ModifierType(0), 0)
    if ok and base:
        keyval = base
    keyval = Gdk.keyval_to_lower(keyval)
    return Gtk.accelerator_name(keyval, Gdk.ModifierType(state & _MOD_MASK))


class ComboEditor(Gtk.Box):
    """The combos being edited: capture, type, remove, clear; shows clashes."""

    def __init__(self, entries: list[Entry], entry: Optional[Entry], accels, single: bool,
                 on_change: Callable[[], None]):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.entries, self.entry, self.single, self.on_change = entries, entry, single, on_change
        self.accels: list[str] = list(accels)
        self.mode: Optional[str] = None  # "set" | "add" while capturing
        self.check = SaveCheck((), (), ())
        self._rows: list[Gtk.Widget] = []

        self.list_group = Adw.PreferencesGroup(title="Keys")
        self.append(self.list_group)

        buttons = Gtk.Box(spacing=6)
        self.set_btn = Gtk.Button(label="Set shortcut")
        self.set_btn.connect("clicked", lambda *_: self.start_capture("set"))
        self.add_btn = Gtk.Button(label="Add another combo", visible=not single)
        self.add_btn.connect("clicked", lambda *_: self.start_capture("add"))
        clear_btn = Gtk.Button(label="Clear")
        clear_btn.connect("clicked", lambda *_: self._replace([]))
        for button in (self.set_btn, self.add_btn, clear_btn):
            buttons.append(button)
        self.append(buttons)

        self.capture_label = Gtk.Label(xalign=0, wrap=True, visible=False, css_classes=["accent"])
        self.append(self.capture_label)

        typed_group = Adw.PreferencesGroup()
        self.typed = Adw.EntryRow(title="Or type it — e.g. super+shift+left", show_apply_button=True)
        self.typed.connect("changed", self._on_typed_changed)
        self.typed.connect("apply", lambda *_: self.commit_typed())
        typed_group.add(self.typed)
        self.append(typed_group)

        self.clash_label = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.append(self.clash_label)

        self._refresh(notify=False)

    # -- capture ---------------------------------------------------------
    def start_capture(self, mode: str) -> None:
        self.mode = mode
        self.capture_label.set_label("Press the keys now…  Esc cancels, Backspace clears.\n"
                                     "If a key does something else instead, type it below.")
        self.capture_label.set_visible(True)
        self.set_btn.grab_focus()
        surface = self._surface()
        if surface is not None:
            surface.inhibit_system_shortcuts(None)

    def stop_capture(self) -> None:
        if self.mode is None:
            return
        self.mode = None
        self.capture_label.set_visible(False)
        surface = self._surface()
        if surface is not None:
            surface.restore_system_shortcuts()

    def _surface(self) -> Optional[Gdk.Toplevel]:
        root = self.get_root()
        surface = root.get_surface() if root is not None else None
        return surface if isinstance(surface, Gdk.Toplevel) else None

    def handle_key(self, keyval: int, keycode: int, state: Gdk.ModifierType) -> bool:
        if self.mode is None:
            return False
        bare = not (state & _MOD_MASK)
        if keyval == Gdk.KEY_Escape and bare:
            self.stop_capture()
            return True
        if keyval == Gdk.KEY_BackSpace and bare:
            self.stop_capture()
            self._replace([])
            return True
        accel = accel_from_key(self.get_display(), keyval, keycode, state)
        if accel is None:
            return True  # bare modifier: keep listening
        mode = self.mode
        self.stop_capture()
        self._take(accel, mode)
        return True

    # -- typed -----------------------------------------------------------
    def _typed_accel(self) -> Optional[str]:
        return parse_typed(self.typed.get_text(), gtk_key_valid)

    @property
    def typed_invalid(self) -> bool:
        return bool(self.typed.get_text().strip()) and self._typed_accel() is None

    def _on_typed_changed(self, row: Adw.EntryRow) -> None:
        if self.typed_invalid:
            row.add_css_class("error")
        else:
            row.remove_css_class("error")
        self.on_change()

    def commit_typed(self) -> list[str]:
        """Apply valid typed text (adds if capturing in add mode, else replaces); return the combos."""
        accel = self._typed_accel()
        if accel:
            mode = "add" if self.mode == "add" else "set"
            self.stop_capture()
            self.typed.set_text("")
            self._take(accel, mode)
        return list(self.accels)

    # -- state -----------------------------------------------------------
    def _take(self, accel: str, mode: str) -> None:
        if mode == "set" or self.single:
            self._replace([accel])
        elif normalize(accel) not in {normalize(a) for a in self.accels}:
            self._replace(self.accels + [accel])

    def _replace(self, accels: list[str]) -> None:
        self.accels = list(accels)
        self._refresh()

    def _remove(self, accel: str) -> None:
        self._replace([a for a in self.accels if a != accel])

    def can_save(self) -> bool:
        return not self.typed_invalid and not self.check.blocked

    def _refresh(self, notify: bool = True) -> None:
        for row in self._rows:
            self.list_group.remove(row)
        self._rows = []
        for accel in self.accels:
            row = Adw.ActionRow(title=GLib.markup_escape_text(accel_to_display(accel)))
            remove = Gtk.Button(icon_name="list-remove-symbolic", valign=Gtk.Align.CENTER,
                                tooltip_text="Remove this combo", css_classes=["flat"])
            remove.connect("clicked", lambda _b, a=accel: self._remove(a))
            row.add_suffix(remove)
            self.list_group.add(row)
            self._rows.append(row)
        if not self.accels:
            row = Adw.ActionRow(title="Unassigned", css_classes=["dim-label"])
            self.list_group.add(row)
            self._rows.append(row)

        self.check = check_all(self.entries, self.entry, self.accels)
        lines = []
        for c in self.check.blocked:
            lines.append(f"✖ {accel_to_display(c.accel)} is used by “{c.other.description}” (locked). Pick another combo.")
        for c in self.check.warnings:
            lines.append(f"⚠ {accel_to_display(c.accel)} is a tiling key (“{c.other.description}”). "
                         "They will fight while tiling is ON.")
        for c in self.check.takeovers:
            lines.append(f"ℹ {accel_to_display(c.accel)} is used by “{c.other.description}”. "
                         "Save will ask to take it over.")
        self.clash_label.set_label("\n".join(lines))
        self.clash_label.set_visible(bool(lines))
        if self.check.blocked:
            self.clash_label.add_css_class("error")
        else:
            self.clash_label.remove_css_class("error")
        if notify:
            self.on_change()


def _frame(dialog: Adw.Dialog, save_btn: Gtk.Button, page: Gtk.Widget) -> None:
    header = Adw.HeaderBar()
    header.pack_end(save_btn)
    scroller = Gtk.ScrolledWindow(child=page, propagate_natural_height=True,
                                  hscrollbar_policy=Gtk.PolicyType.NEVER)
    view = Adw.ToolbarView()
    view.add_top_bar(header)
    view.set_content(scroller)
    dialog.set_child(view)


def _page() -> Gtk.Box:
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                   margin_top=12, margin_bottom=18, margin_start=18, margin_end=18)


class EditDialog(Adw.Dialog):
    def __init__(self, entry: Entry, entries: list[Entry], tiling_on: bool,
                 on_save: Callable, on_reset: Callable, on_delete: Callable):
        super().__init__(title=entry.description, content_width=560)
        self.entry = entry
        self.custom = entry.source == "custom"
        self._on_save = on_save
        self.save_btn = Gtk.Button(label="Save", css_classes=["suggested-action"])
        self.save_btn.connect("clicked", lambda *_: self._save())

        page = _page()
        self.name_row = self.command_row = None
        if self.custom:
            group = Adw.PreferencesGroup(title="Shortcut")
            self.name_row = Adw.EntryRow(title="Name", text=entry.name or entry.description)
            self.command_row = Adw.EntryRow(title="Command", text=entry.command or "")
            for row in (self.name_row, self.command_row):
                row.connect("changed", lambda *_: self._update())
                group.add(row)
            page.append(group)

        self.editor = ComboEditor(entries, entry, entry.accels, single=self.custom, on_change=self._update)
        page.append(self.editor)

        actions = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        if self.custom:
            delete = Gtk.Button(label="Delete shortcut", css_classes=["destructive-action"],
                                sensitive=not tiling_on)
            if tiling_on:
                delete.set_tooltip_text(ADD_DELETE_LOCK)
            delete.connect("clicked", lambda *_: on_delete(self, entry))
            actions.append(delete)
        else:
            reset = Gtk.Button(label="Reset to default")
            reset.connect("clicked", lambda *_: on_reset(self, entry))
            actions.append(reset)
        page.append(actions)

        _frame(self, self.save_btn, page)
        self.connect("closed", lambda *_: self.editor.stop_capture())
        self._update()

    def handle_capture_key(self, keyval: int, keycode: int, state: Gdk.ModifierType) -> bool:
        return self.editor.handle_key(keyval, keycode, state)

    def _update(self) -> None:
        ok = self.editor.can_save()
        if self.custom:
            ok = ok and bool(self.name_row.get_text().strip()) and bool(self.command_row.get_text().strip())
        self.save_btn.set_sensitive(ok)

    def _save(self) -> None:
        accels = self.editor.commit_typed()
        name = self.name_row.get_text().strip() if self.custom else None
        command = self.command_row.get_text().strip() if self.custom else None
        self._on_save(self, self.entry, accels, name, command)


class AddDialog(Adw.Dialog):
    def __init__(self, entries: list[Entry], on_save: Callable):
        super().__init__(title="Add shortcut", content_width=560)
        self._on_save = on_save
        self.save_btn = Gtk.Button(label="Save", css_classes=["suggested-action"])
        self.save_btn.connect("clicked", lambda *_: self._save())

        page = _page()
        group = Adw.PreferencesGroup(title="Shortcut")
        self.name_row = Adw.EntryRow(title="Name")
        self.command_row = Adw.EntryRow(title="Command")
        for row in (self.name_row, self.command_row):
            row.connect("changed", lambda *_: self._update())
            group.add(row)
        page.append(group)

        self.editor = ComboEditor(entries, None, [], single=True, on_change=self._update)
        page.append(self.editor)

        _frame(self, self.save_btn, page)
        self.connect("closed", lambda *_: self.editor.stop_capture())
        self._update()

    def handle_capture_key(self, keyval: int, keycode: int, state: Gdk.ModifierType) -> bool:
        return self.editor.handle_key(keyval, keycode, state)

    def _update(self) -> None:
        has_combo = bool(self.editor.accels) or (self.editor._typed_accel() is not None)
        self.save_btn.set_sensitive(
            self.editor.can_save() and has_combo
            and bool(self.name_row.get_text().strip()) and bool(self.command_row.get_text().strip()))

    def _save(self) -> None:
        accels = self.editor.commit_typed()
        if not accels:
            return
        self._on_save(self, self.name_row.get_text().strip(), self.command_row.get_text().strip(), accels[0])
```

- [ ] **Step 2: Import and smoke check**

Run: `python3 -c "import spark_menu.app.editor as e; print(e.EditDialog, e.AddDialog)"`
Expected: prints both classes, no errors.

Run (needs the desktop display; skip if `DISPLAY` is unset):

```bash
timeout 5 python3 - <<'EOF'
import gi; gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gdk
from spark_menu.keymap.model import load
from spark_menu.app.editor import EditDialog, AddDialog, accel_from_key
app = Adw.Application(application_id="dev.spark.MenuSmoke")
def activate(a):
    w = Adw.ApplicationWindow(application=a); w.present()
    entries, _, tiling_on = load()
    e = next(x for x in entries if x.editable and x.accels)
    d = EditDialog(e, entries, tiling_on, print, print, print); d.present(w)
    AddDialog(entries, print)
    print("ok", e.description, accel_from_key(Gdk.Display.get_default(), Gdk.KEY_exclam,
          Gdk.Display.get_default().map_keyval(Gdk.KEY_1)[1][0].keycode,
          Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.SUPER_MASK))
    GLib.timeout_add(500, a.quit)
app.connect("activate", activate); app.run([])
EOF
```

Expected: a line `ok <some description> <Shift><Super>1` and exit 0 (the window flashes briefly).

- [ ] **Step 3: Run the suite**

Run: `python3 -m pytest -q`
Expected: all pass.

- [ ] **Step 4: Commit**

```bash
git add spark_menu/app/editor.py
git commit -m "Add edit and add-shortcut dialogs with key capture and clash hints

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Window integration, docs, kit

**Files:**
- Modify: `spark_menu/app/window.py` (full replacement below), `README.md`, `~/Butcher/DGX-SetUp/10-spark-menu/README-DGX.md` (outside the repo; not committed)

**Interfaces:**
- Consumes: `EditDialog`, `AddDialog` (Task 5); `Writer`, `WriteError` (Task 4); `check_all`, `SaveCheck` (Task 3); `ADD_DELETE_LOCK` (Task 2); `Entry.ident/editable/unassigned/lock/clashes`, `load`, `filter_entries`, `group_entries`, `accel_to_display`.

- [ ] **Step 1: Replace** `spark_menu/app/window.py` with:

```python
"""Spark Menu window: every live shortcut, searchable and editable."""

from __future__ import annotations

from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from ..keymap.conflicts import SaveCheck, check_all  # noqa: E402
from ..keymap.locks import ADD_DELETE_LOCK  # noqa: E402
from ..keymap.model import Entry, accel_to_display, filter_entries, group_entries, load  # noqa: E402
from ..keymap.writer import WriteError, Writer  # noqa: E402
from .editor import AddDialog, EditDialog  # noqa: E402

APP_ID = "dev.spark.Menu"

CSS = """
.keycap {
  font-family: monospace;
  font-weight: bold;
  padding: 2px 8px;
  border-radius: 6px;
  border: 1px solid alpha(currentColor, 0.3);
  background: alpha(currentColor, 0.08);
}
.inactive { opacity: 0.45; }
.notes { padding: 6px 12px; }
.clash { color: @warning_color; }
"""


def _keys_box(entry: Entry) -> Gtk.Box:
    box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
    if entry.unassigned:
        box.append(Gtk.Label(label="Unassigned", css_classes=["dim-label"]))
        return box
    for i, combo in enumerate(entry.display):
        if i:
            box.append(Gtk.Label(label="or", css_classes=["dim-label"]))
        for j, part in enumerate(combo.split(" + ")):
            if j:
                box.append(Gtk.Label(label="+", css_classes=["dim-label"]))
            box.append(Gtk.Label(label=part, css_classes=["keycap"]))
    return box


def _q(text: str) -> str:
    return f"“{text}”"


class KeysWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Spark Menu — Keybindings",
                         default_width=900, default_height=700)
        self.entries: list[Entry] = []
        self.notes: list[str] = []
        self.tiling_on = False
        self.writer = Writer()
        self._groups: list[Adw.PreferencesGroup] = []

        self.search = Gtk.SearchEntry(
            placeholder_text="Search shortcuts — e.g. swap, super shift, workspace", hexpand=True)
        self.search.connect("search-changed", lambda *_: self._render())

        self.status = Gtk.Label()
        self.add_btn = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Add shortcut")
        self.add_btn.connect("clicked", lambda *_: self._open_add())
        self.clash_toggle = Gtk.ToggleButton(label="Clashes", tooltip_text="Show only shortcuts that clash")
        self.unassigned_toggle = Gtk.ToggleButton(label="Unassigned",
                                                  tooltip_text="Also show shortcuts with no keys")
        for toggle in (self.clash_toggle, self.unassigned_toggle):
            toggle.connect("toggled", lambda *_: self._render())

        header = Adw.HeaderBar()
        header.set_title_widget(self.search)
        header.pack_start(self.add_btn)
        header.pack_end(self.status)
        header.pack_end(self.unassigned_toggle)
        header.pack_end(self.clash_toggle)

        self.page = Adw.PreferencesPage(vexpand=True)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body.append(self.page)
        self.notes_label = Gtk.Label(xalign=0, wrap=True, visible=False,
                                     css_classes=["dim-label", "caption", "notes"])
        body.append(self.notes_label)
        self.toasts = Adw.ToastOverlay(child=body)

        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.set_content(self.toasts)
        self.set_content(view)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

        self.reload()
        self.search.grab_focus()

    # -- loading and showing ----------------------------------------------
    def reload(self) -> None:
        self.entries, self.notes, self.tiling_on = load()
        self.status.set_label(f"Tiling: {'ON' if self.tiling_on else 'OFF'}")
        if self.tiling_on:
            self.status.remove_css_class("dim-label")
        else:
            self.status.add_css_class("dim-label")
        self.add_btn.set_sensitive(not self.tiling_on)
        self.add_btn.set_tooltip_text(ADD_DELETE_LOCK if self.tiling_on else "Add shortcut")
        self.notes_label.set_label("\n".join(self.notes))
        self.notes_label.set_visible(bool(self.notes))
        self._render()

    def _on_key(self, _ctrl, keyval, keycode, state) -> bool:
        dialog = self.get_visible_dialog()
        if dialog is not None:
            handler = getattr(dialog, "handle_capture_key", None)
            return bool(handler and handler(keyval, keycode, state))
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _render(self) -> None:
        for group in self._groups:
            self.page.remove(group)
        self._groups = []
        shown = filter_entries(self.entries, self.search.get_text())
        if not self.unassigned_toggle.get_active():
            shown = [e for e in shown if not e.unassigned]
        if self.clash_toggle.get_active():
            shown = [e for e in shown if e.clashes]
        for name, items in group_entries(shown):
            group = Adw.PreferencesGroup(title=name)
            for entry in items:
                group.add(self._row(entry))
            self.page.add(group)
            self._groups.append(group)
        if not self._groups:
            empty = Adw.PreferencesGroup(title="No shortcuts match")
            self.page.add(empty)
            self._groups.append(empty)

    def _row(self, entry: Entry) -> Adw.ActionRow:
        row = Adw.ActionRow(title=GLib.markup_escape_text(entry.description))
        subtitle = []
        if not entry.active:
            subtitle.append("tiling off")
            row.add_css_class("inactive")
        if entry.lock:
            subtitle.append(entry.lock)
            row.add_prefix(Gtk.Image(icon_name="changes-prevent-symbolic", tooltip_text=entry.lock))
        if subtitle:
            row.set_subtitle(GLib.markup_escape_text(" · ".join(subtitle)))
        if entry.clashes:
            row.add_prefix(Gtk.Image(icon_name="dialog-warning-symbolic", css_classes=["clash"],
                                     tooltip_text="Clashes with: " + ", ".join(entry.clashes)))
        row.add_suffix(_keys_box(entry))
        if entry.editable:
            row.set_activatable(True)
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", lambda _r, e=entry: self._open_edit(e))
        return row

    # -- dialogs ------------------------------------------------------------
    def _toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    def _open_edit(self, entry: Entry) -> None:
        EditDialog(entry, self.entries, self.tiling_on, self._save_edit, self._reset, self._delete).present(self)

    def _open_add(self) -> None:
        if self.tiling_on:
            self._toast(ADD_DELETE_LOCK)
            return
        AddDialog(self.entries, self._save_add).present(self)

    def _fresh(self, entry: Entry) -> tuple[Optional[Entry], Optional[str]]:
        """Reload, then return the shortcut as it is now and why it can't be changed (None if it can)."""
        self.reload()
        current = next((e for e in self.entries if e.ident == entry.ident), None)
        if current is None:
            return None, "That shortcut no longer exists"
        return current, current.lock

    def _blocked_text(self, check: SaveCheck) -> str:
        c = check.blocked[0]
        return f"{accel_to_display(c.accel)} is used by {_q(c.other.description)} (locked)"

    # -- saving -------------------------------------------------------------
    def _save_edit(self, dialog, entry: Entry, accels: list[str], name, command) -> None:
        current, reason = self._fresh(entry)
        if reason:
            self._toast(reason)
            dialog.force_close()
            return
        check = check_all(self.entries, current, accels)
        if check.blocked:
            self._toast(self._blocked_text(check))
            return
        if current.source == "custom":
            def apply():
                self.writer.update_custom(current, name, command, accels[0] if accels else "")
        else:
            def apply():
                self.writer.set_accels(current, accels)
        self._write(dialog, check, apply, f"Saved {_q(name or current.description)}")

    def _save_add(self, dialog, name: str, command: str, accel: str) -> None:
        self.reload()
        if self.tiling_on:
            self._toast(ADD_DELETE_LOCK)
            dialog.force_close()
            return
        check = check_all(self.entries, None, [accel])
        if check.blocked:
            self._toast(self._blocked_text(check))
            return
        self._write(dialog, check, lambda: self.writer.add_custom(name, command, accel), f"Added {_q(name)}")

    def _write(self, dialog, check: SaveCheck, apply: Callable[[], object], done: str) -> None:
        if check.warnings:
            done += " — clashes with a tiling key"

        def run():
            try:
                if check.takeovers:
                    self.writer.take_over(list(check.takeovers), apply)
                else:
                    apply()
            except WriteError as exc:
                self.reload()
                self._toast(f"Not saved: {exc}")
                return
            dialog.force_close()
            self.reload()
            self._toast(done)

        if not check.takeovers:
            run()
            return
        body = "\n".join(f"{accel_to_display(c.accel)} is used by {_q(c.other.description)}."
                         for c in check.takeovers)
        alert = Adw.AlertDialog(heading="Take over the shortcut?",
                                body=body + "\nTaking it over removes it from there.")
        alert.add_response("cancel", "Cancel")
        alert.add_response("take", "Take over")
        alert.set_response_appearance("take", Adw.ResponseAppearance.SUGGESTED)
        alert.set_default_response("take")
        alert.set_close_response("cancel")
        alert.connect("response", lambda _a, response: run() if response == "take" else None)
        alert.present(self)

    def _reset(self, dialog, entry: Entry) -> None:
        self._confirm(f"Reset {_q(entry.description)}?", "It goes back to GNOME's default keys.", "Reset",
                      lambda: self._act(dialog, entry, False, self.writer.reset,
                                        f"Reset {_q(entry.description)}"))

    def _delete(self, dialog, entry: Entry) -> None:
        self._confirm(f"Delete {_q(entry.description)}?", "This custom shortcut will be removed.", "Delete",
                      lambda: self._act(dialog, entry, True, self.writer.delete_custom,
                                        f"Deleted {_q(entry.description)}"))

    def _act(self, dialog, entry: Entry, deleting: bool, action: Callable[[Entry], object], done: str) -> None:
        current, reason = self._fresh(entry)
        if reason is None and deleting and self.tiling_on:
            reason = ADD_DELETE_LOCK
        if reason:
            self._toast(reason)
            dialog.force_close()
            return
        try:
            action(current)
        except WriteError as exc:
            self.reload()
            self._toast(f"Not saved: {exc}")
            return
        dialog.force_close()
        self.reload()
        self._toast(done)

    def _confirm(self, heading: str, body: str, label: str, then: Callable[[], None]) -> None:
        alert = Adw.AlertDialog(heading=heading, body=body)
        alert.add_response("cancel", "Cancel")
        alert.add_response("ok", label)
        alert.set_response_appearance("ok", Adw.ResponseAppearance.DESTRUCTIVE)
        alert.set_close_response("cancel")
        alert.connect("response", lambda _a, response: then() if response == "ok" else None)
        alert.present(self)


class SparkMenuApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_startup(self):
        Adw.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        window = self.props.active_window
        if window:
            window.reload()
        else:
            window = KeysWindow(self)
        window.present()


def run_app() -> int:
    # argv is not forwarded so `keys` isn't parsed as a GApplication argument.
    return SparkMenuApp().run([])
```

- [ ] **Step 2: Docs.** In `README.md`, replace the first paragraph and the `Next:` line so the file reads:

```markdown
# Spark Menu

Keyboard-driven menu for the DGX Spark's GNOME desktop, after Omarchy's
`SUPER+K` / `SUPER+SPACE` menus. The `SUPER+K` window lists every live
shortcut (GNOME, Forge tiling, custom, dock), grouped and searchable, and
lets you change them.

    bash install.sh            # ~/.local/bin/spark-menu + SUPER+K (no autostart)
    spark-menu keys            # window   (or SUPER+K, or `omarchy-tiling keys`)
    spark-menu keys --print    # terminal
    python3 -m pytest          # tests (needs python3-pytest)

Editing: click a row to set, add, remove, clear or reset its keys (or type
them, e.g. `super+shift+left`); **+** adds a custom command shortcut.
⚠ marks clashes (the **Clashes** toggle shows only those); **Unassigned**
shows shortcuts with no keys. 🔒 rows can't be edited: Forge tiling keys and
dock keys always, and while tiling is ON the GNOME keys `omarchy-tiling` has
borrowed (adding/deleting custom shortcuts waits for tiling OFF too).

Layout: `spark_menu/keymap/` reads, checks and writes shortcuts (no GTK);
`spark_menu/app/` is the GTK4/libadwaita window and dialogs. Specs and plans
live in `docs/superpowers/`.

Next: (C) `SUPER+SPACE` launcher.
Note: GNOME binds `SUPER+SPACE` to keyboard-layout switching today.
```

In `~/Butcher/DGX-SetUp/10-spark-menu/README-DGX.md`, change the title to `# Step 10 — Spark Menu (keybinding cheat sheet + manager)` and add after the `## Use` block:

```markdown
In the window, click a row to change its keys; **+** adds a custom shortcut.
Rows with 🔒 are owned by Forge/the dock, or by `omarchy-tiling` while tiling is ON.
```

- [ ] **Step 3: Run the suite and a live smoke test**

Run: `python3 -m pytest -q`
Expected: all pass.

Run: `timeout 4 bin/spark-menu keys; echo exit=$?`
Expected: window opens and is killed by timeout (`exit=124`), no Python traceback on stderr.

- [ ] **Step 4: Commit** (repo only; the Butcher README is outside the repo)

```bash
git add spark_menu/app/window.py README.md
git commit -m "Editable keybindings window: dialogs, clash badges, toggles, take-over

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 5: Manual checks at the desktop (report results; do not skip silently)**

With tiling OFF:
1. `SUPER+K`, click "Show the notification list" (or any harmless GNOME row), **Set shortcut**, press `SUPER+ALT+N`, Save → toast "Saved …", row shows the new keys. Then **Reset to default** → back to the original.
2. Type `super+alt+n` in the type-it box instead of pressing → same result.
3. Give another harmless shortcut a combo already used by an editable row → Save asks "Take over the shortcut?"; Cancel changes nothing.
4. **+** → Name `Test`, Command `true`, combo `SUPER+ALT+J` → row appears under Custom; open it → **Delete shortcut** → gone.
5. **Clashes** toggle shows only ⚠ rows; **Unassigned** adds rows with no keys.

With tiling ON (`omarchy-tiling on`; only if the user agrees to turn it on):
6. "Close window" shows 🔒 "Set by tiling — turn tiling off to edit"; **+** is disabled.
7. Edit Voxtype's custom binding, then `omarchy-tiling off` → the edit survived. Set it back.
```

