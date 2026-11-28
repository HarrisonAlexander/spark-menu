# Spark Menu v1 (Keybinding Cheat Sheet) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A GTK4/libadwaita window, opened with `SUPER+K` or `spark-menu keys`, that lists every live keyboard shortcut on the Spark, grouped and searchable.

**Architecture:** A GTK-free `spark_menu/keymap/` package reads shortcuts from `gsettings list-recursively` (one call per schema), maps them to descriptions and groups, and produces `Entry` objects. `spark_menu/app/window.py` only displays them. `spark_menu/cli.py` dispatches `keys` (window) and `keys --print` (terminal).

**Tech Stack:** Python 3.12, PyGObject with GTK 4.14 + libadwaita 1.5 (system packages, already installed), pytest 7.4 (`python3-pytest` from apt), `gsettings` CLI, bash.

Spec: `docs/superpowers/specs/2026-11-28-keybinding-cheatsheet-design.md`

## Global Constraints

- Box: DGX Spark, aarch64, Ubuntu 24.04, GNOME 46 on **X11**. Repo: `/home/h/projects/spark-menu`.
- v1 is **read-only**: never write to gsettings except the one `SUPER+K` custom keybinding added by `install.sh`.
- Nothing is added to autostart. `SUPER+K` is always on.
- `spark_menu/keymap/` must not import `gi`/GTK.
- Forge schema dir: `~/.local/share/gnome-shell/extensions/forge@jmmaranan.com/schemas`; Forge UUID `forge@jmmaranan.com`.
- Tiling state file: `~/.local/state/omarchy-tiling/active` (written by `omarchy-tiling on`).
- Group display order: Tiling, Windows, Workspaces, Apps, System, Custom, Other.
- Display key format: modifiers in order SUPER, CTRL, ALT, SHIFT, joined with ` + ` (e.g. `SUPER + SHIFT + ←`).
- Application id: `dev.spark.Menu`.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Run tests from the repo root with `python3 -m pytest`.

## File Structure

```
pyproject.toml                    pytest config (pythonpath = ".")
bin/spark-menu                    executable entry; puts repo root on sys.path, calls cli.main
spark_menu/__init__.py
spark_menu/cli.py                 argparse: `keys [--print]`; print_cheatsheet()
spark_menu/keymap/__init__.py
spark_menu/keymap/sources.py      gsettings runner, value parsing, Raw records, read_all(), tiling_active()
spark_menu/keymap/catalog.py      GROUP_ORDER, CATALOG, describe()
spark_menu/keymap/model.py        Entry, accel_to_display(), build_entries(), filter_entries(), group_entries(), load()
spark_menu/app/__init__.py
spark_menu/app/window.py          Adw.Application + KeysWindow
tests/fakes.py                    fake gsettings runner
tests/test_sources.py
tests/test_catalog.py
tests/test_model.py
tests/test_cli.py
install.sh                        symlink into ~/.local/bin, register SUPER+K
README.md
```

Outside the repo (Task 6): `~/.local/bin/omarchy-tiling` (and its kit copy), `~/Butcher/DGX-SetUp/10-spark-menu/`, `~/Butcher/DGX-SetUp/README.md`.

---

### Task 1: Scaffold + shortcut sources

**Files:**
- Create: `pyproject.toml`, `spark_menu/__init__.py`, `spark_menu/keymap/__init__.py`, `spark_menu/keymap/sources.py`, `tests/fakes.py`, `tests/test_sources.py`

**Interfaces:**
- Produces:
  - `Runner = Callable[[list[str]], Optional[str]]`: takes gsettings args (without the `gsettings` word) and returns stripped stdout, or `None` on failure.
  - `gsettings_runner(args: list[str]) -> Optional[str]`
  - `parse_value(text: str) -> object`
  - `@dataclass(frozen=True) Raw(source: str, key: str, accels: tuple[str, ...], name: Optional[str] = None, command: Optional[str] = None)`
  - `read_all(run: Runner = gsettings_runner) -> tuple[list[Raw], list[str]]`: returns `(raws, notes)`
  - `tiling_active(run: Runner = gsettings_runner, state_file: str = STATE_FILE) -> bool`
  - Constants `FORGE_SCHEMADIR`, `FORGE_UUID`, `STATE_FILE`, `CUSTOM_SCHEMA`
  - `tests/fakes.py`: `fake_runner(table: dict[tuple[str, ...], str]) -> Runner`

- [ ] **Step 1: Install pytest and create the scaffold**

```bash
sudo apt-get install -y python3-pytest
cd /home/h/projects/spark-menu
mkdir -p spark_menu/keymap spark_menu/app tests bin
touch spark_menu/__init__.py spark_menu/keymap/__init__.py spark_menu/app/__init__.py
```

`pyproject.toml`:

```toml
[project]
name = "spark-menu"
version = "0.1.0"
requires-python = ">=3.12"

[tool.pytest.ini_options]
pythonpath = ["."]
testpaths = ["tests"]
```

`tests/fakes.py`:

```python
"""A fake gsettings runner: maps an args tuple to the stdout gsettings would print."""


def fake_runner(table):
    def run(args):
        return table.get(tuple(args))

    return run
```

- [ ] **Step 2: Write the failing tests**

`tests/test_sources.py`:

```python
from spark_menu.keymap import sources
from spark_menu.keymap.sources import Raw, parse_value, read_all, tiling_active
from tests.fakes import fake_runner

WM = "org.gnome.desktop.wm.keybindings"
SHELL = "org.gnome.shell.keybindings"
MEDIA = "org.gnome.settings-daemon.plugins.media-keys"
FORGE = "org.gnome.shell.extensions.forge.keybindings"
DOCK = "org.gnome.shell.extensions.dash-to-dock"
CUSTOM_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/voxtype/"


def lr(schema, *lines, schemadir=None):
    args = (["--schemadir", schemadir] if schemadir else []) + ["list-recursively", schema]
    return tuple(args), "\n".join(f"{schema} {line}" for line in lines)


def base_table():
    table = dict(
        [
            lr(WM, "close ['<Super>w', '<Alt>F4']", "minimize @as []", "show-desktop ['']"),
            lr(SHELL, "toggle-overview ['<Super>s']"),
            lr(
                MEDIA,
                "screensaver ['<Super>l']",
                "volume-step 6",
                f"custom-keybindings ['{CUSTOM_PATH}']",
            ),
            lr(f"{sources.CUSTOM_SCHEMA}:{CUSTOM_PATH}",
               "binding '<Primary><Shift>d'", "command 'voxtype toggle'", "name 'Voxtype dictation'"),
            lr(FORGE, "window-focus-left ['<Super>Left']", "mod-mask-mouse-tile 'None'",
               schemadir=sources.FORGE_SCHEMADIR),
            lr(DOCK, "hot-keys true", "app-hotkey-1 ['<Super>1']", "dash-max-icon-size 48"),
        ]
    )
    return table


def test_parse_value_variants():
    assert parse_value("['<Super>w', '<Alt>F4']") == ["<Super>w", "<Alt>F4"]
    assert parse_value("@as []") == []
    assert parse_value("true") is True
    assert parse_value("false") is False
    assert parse_value("'<Primary><Shift>d'") == "<Primary><Shift>d"
    assert parse_value("6") == 6
    assert parse_value("uint32 15") == "uint32 15"


def test_read_all_collects_list_values_and_drops_blanks():
    raws, notes = read_all(fake_runner(base_table()))
    by_key = {(r.source, r.key): r for r in raws}
    assert by_key[("wm", "close")].accels == ("<Super>w", "<Alt>F4")
    assert by_key[("wm", "minimize")].accels == ()
    assert by_key[("wm", "show-desktop")].accels == ()
    assert by_key[("shell", "toggle-overview")].accels == ("<Super>s",)
    assert by_key[("media", "screensaver")].accels == ("<Super>l",)
    assert ("media", "volume-step") not in by_key
    assert ("media", "custom-keybindings") not in by_key


def test_read_all_custom_bindings():
    raws, _ = read_all(fake_runner(base_table()))
    custom = [r for r in raws if r.source == "custom"]
    assert custom == [
        Raw("custom", CUSTOM_PATH, ("<Primary><Shift>d",), name="Voxtype dictation", command="voxtype toggle")
    ]


def test_read_all_forge_uses_schemadir_and_skips_mouse_mask():
    raws, _ = read_all(fake_runner(base_table()))
    forge = {r.key: r for r in raws if r.source == "forge"}
    assert forge["window-focus-left"].accels == ("<Super>Left",)
    assert "mod-mask-mouse-tile" not in forge


def test_dock_hotkeys_only_when_enabled():
    raws, _ = read_all(fake_runner(base_table()))
    assert any(r.source == "dock" and r.key == "app-hotkey-1" for r in raws)
    assert not any(r.source == "dock" and r.key == "dash-max-icon-size" for r in raws)

    table = base_table()
    table.update([lr(DOCK, "hot-keys false", "app-hotkey-1 ['<Super>1']")])
    raws, _ = read_all(fake_runner(table))
    assert not any(r.source == "dock" for r in raws)


def test_missing_schemas_become_notes():
    table = base_table()
    del table[lr(FORGE, schemadir=sources.FORGE_SCHEMADIR)[0]]
    del table[lr(DOCK)[0]]
    raws, notes = read_all(fake_runner(table))
    assert not any(r.source == "forge" for r in raws)
    assert "Forge not installed — tiling shortcuts not shown" in notes
    assert "Ubuntu dock settings not found — dock hotkeys not shown" in notes
    # mutter schemas are absent from the table too, and stay silent
    assert not any("mutter" in n for n in notes)


def test_tiling_active(tmp_path):
    state = tmp_path / "active"
    enabled = {("get", "org.gnome.shell", "enabled-extensions"): "['ding@rastersoft.com', 'forge@jmmaranan.com']"}
    disabled = {("get", "org.gnome.shell", "enabled-extensions"): "['ding@rastersoft.com']"}
    assert tiling_active(fake_runner(enabled), str(state)) is False
    state.write_text("")
    assert tiling_active(fake_runner(enabled), str(state)) is True
    assert tiling_active(fake_runner(disabled), str(state)) is False
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_sources.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'spark_menu.keymap.sources'`

- [ ] **Step 4: Write the implementation**

`spark_menu/keymap/sources.py`:

```python
"""Where GNOME keeps keyboard shortcuts, and reading them via `gsettings`.

Each schema is read with one `gsettings list-recursively` call. No GTK here.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable, Optional

Runner = Callable[[list[str]], Optional[str]]

FORGE_UUID = "forge@jmmaranan.com"
FORGE_SCHEMADIR = os.path.expanduser(f"~/.local/share/gnome-shell/extensions/{FORGE_UUID}/schemas")
STATE_FILE = os.path.expanduser("~/.local/state/omarchy-tiling/active")
MEDIA_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM_SCHEMA = f"{MEDIA_SCHEMA}.custom-keybinding"
DOCK_SCHEMA = "org.gnome.shell.extensions.dash-to-dock"

# (source id, schema, schemadir, note shown when the schema is missing; None = stay silent)
PLAIN_SOURCES = [
    ("wm", "org.gnome.desktop.wm.keybindings", None, "GNOME window shortcuts not available"),
    ("shell", "org.gnome.shell.keybindings", None, "GNOME Shell shortcuts not available"),
    ("mutter", "org.gnome.mutter.keybindings", None, None),
    ("mutter", "org.gnome.mutter.wayland.keybindings", None, None),
    ("media", MEDIA_SCHEMA, None, "Media/system shortcuts not available"),
    ("forge", "org.gnome.shell.extensions.forge.keybindings", FORGE_SCHEMADIR,
     "Forge not installed — tiling shortcuts not shown"),
]

SKIP = {("forge", "mod-mask-mouse-tile"), ("media", "custom-keybindings")}


@dataclass(frozen=True)
class Raw:
    source: str
    key: str
    accels: tuple[str, ...]
    name: Optional[str] = None
    command: Optional[str] = None


def gsettings_runner(args: list[str]) -> Optional[str]:
    try:
        proc = subprocess.run(["gsettings", *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def parse_value(text: str) -> object:
    t = text.strip()
    if t.startswith("@as "):
        t = t[4:]
    if t in ("true", "false"):
        return t == "true"
    try:
        return ast.literal_eval(t)
    except (ValueError, SyntaxError):
        return t


def _clean(values: list) -> tuple[str, ...]:
    return tuple(v for v in values if isinstance(v, str) and v.strip())


def _list_recursively(run: Runner, schema: str, schemadir: Optional[str] = None) -> Optional[dict[str, object]]:
    args = (["--schemadir", schemadir] if schemadir else []) + ["list-recursively", schema]
    out = run(args)
    if out is None:
        return None
    values: dict[str, object] = {}
    for line in out.splitlines():
        parts = line.split(" ", 2)
        if len(parts) != 3 or parts[0] != schema:
            continue
        values[parts[1]] = parse_value(parts[2])
    return values


def _custom(run: Runner, paths: list) -> list[Raw]:
    raws = []
    for path in paths:
        if not isinstance(path, str):
            continue
        values = _list_recursively(run, f"{CUSTOM_SCHEMA}:{path}")
        if values is None:
            print(f"spark-menu: could not read custom shortcut {path}", file=sys.stderr)
            continue
        binding = values.get("binding")
        accels = _clean([binding]) if isinstance(binding, str) else ()
        raws.append(Raw("custom", path, accels,
                        name=str(values.get("name") or path), command=str(values.get("command") or "")))
    return raws


def read_all(run: Runner = gsettings_runner) -> tuple[list[Raw], list[str]]:
    raws: list[Raw] = []
    notes: list[str] = []
    for source, schema, schemadir, note in PLAIN_SOURCES:
        values = _list_recursively(run, schema, schemadir)
        if values is None:
            if note:
                notes.append(note)
            continue
        for key in sorted(values):
            value = values[key]
            if (source, key) in SKIP or not isinstance(value, list):
                continue
            raws.append(Raw(source, key, _clean(value)))
        if source == "media":
            paths = values.get("custom-keybindings")
            raws.extend(_custom(run, paths if isinstance(paths, list) else []))

    dock = _list_recursively(run, DOCK_SCHEMA)
    if dock is None:
        notes.append("Ubuntu dock settings not found — dock hotkeys not shown")
    elif dock.get("hot-keys") is True:
        for key in sorted(dock):
            value = dock[key]
            if key.startswith("app-hotkey-") and isinstance(value, list):
                raws.append(Raw("dock", key, _clean(value)))
    return raws, notes


def tiling_active(run: Runner = gsettings_runner, state_file: str = STATE_FILE) -> bool:
    if not os.path.exists(state_file):
        return False
    enabled = run(["get", "org.gnome.shell", "enabled-extensions"])
    if enabled is None:
        return False
    value = parse_value(enabled)
    return isinstance(value, list) and FORGE_UUID in value
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_sources.py -v`
Expected: 7 passed

- [ ] **Step 6: Live smoke check**

Run: `python3 -c "from spark_menu.keymap.sources import read_all; r,n=read_all(); print(len(r), n)"`
Expected: more than 100 records and `[]` notes (Forge and the dock are installed on the Spark).

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml spark_menu tests
git commit -m "feat: read keyboard shortcuts from gsettings

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Descriptions and groups (catalog)

**Files:**
- Create: `spark_menu/keymap/catalog.py`, `tests/test_catalog.py`

**Interfaces:**
- Consumes: `Raw` from Task 1 (`source`, `key`, `name`)
- Produces:
  - `GROUP_ORDER: list[str] = ["Tiling", "Windows", "Workspaces", "Apps", "System", "Custom", "Other"]`
  - `describe(source: str, key: str, name: Optional[str] = None) -> tuple[str, str]`: returns `(description, group)`
  - `humanize(key: str) -> str`

- [ ] **Step 1: Write the failing tests**

`tests/test_catalog.py`:

```python
from spark_menu.keymap.catalog import GROUP_ORDER, describe, humanize


def test_group_order():
    assert GROUP_ORDER == ["Tiling", "Windows", "Workspaces", "Apps", "System", "Custom", "Other"]


def test_known_keys():
    assert describe("wm", "close") == ("Close window", "Windows")
    assert describe("forge", "window-swap-left") == ("Swap window left", "Tiling")
    assert describe("media", "screensaver") == ("Lock screen", "System")
    assert describe("forge", "workspace-active-tile-toggle") == ("Workspace tiled ↔ floating", "Tiling")


def test_numbered_patterns():
    assert describe("wm", "switch-to-workspace-3") == ("Go to workspace 3", "Workspaces")
    assert describe("wm", "move-to-workspace-10") == ("Move window to workspace 10", "Workspaces")
    assert describe("dock", "app-hotkey-4") == ("Open dock app 4", "Apps")
    assert describe("shell", "switch-to-application-2") == ("Open dock app 2", "Apps")
    assert describe("shell", "open-new-window-application-5") == ("New window of dock app 5", "Apps")
    assert describe("mutter", "switch-to-session-7") == ("Switch to virtual terminal 7", "System")


def test_custom_uses_name():
    assert describe("custom", "/x/voxtype/", name="Voxtype dictation") == ("Voxtype dictation", "Custom")


def test_unknown_keys_fall_back():
    assert describe("wm", "some-new-thing") == ("Some new thing", "Other")
    assert describe("forge", "window-frobnicate") == ("Window frobnicate", "Tiling")
    assert describe("media", "rfkill") == ("Rfkill", "System")


def test_humanize():
    assert humanize("move-to-monitor-left") == "Move to monitor left"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_catalog.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'spark_menu.keymap.catalog'`

- [ ] **Step 3: Write the implementation**

`spark_menu/keymap/catalog.py`:

```python
"""Human descriptions and groups for shortcut keys."""

from __future__ import annotations

import re
from typing import Optional

GROUP_ORDER = ["Tiling", "Windows", "Workspaces", "Apps", "System", "Custom", "Other"]

_W, _WS, _A, _S, _T = "Windows", "Workspaces", "Apps", "System", "Tiling"

CATALOG: dict[tuple[str, str], tuple[str, str]] = {
    # GNOME window manager
    ("wm", "close"): ("Close window", _W),
    ("wm", "toggle-fullscreen"): ("Fullscreen", _W),
    ("wm", "toggle-maximized"): ("Maximize / restore", _W),
    ("wm", "maximize"): ("Maximize", _W),
    ("wm", "unmaximize"): ("Restore size", _W),
    ("wm", "minimize"): ("Minimize", _W),
    ("wm", "begin-move"): ("Move window with keyboard", _W),
    ("wm", "begin-resize"): ("Resize window with keyboard", _W),
    ("wm", "switch-windows"): ("Cycle windows", _W),
    ("wm", "switch-windows-backward"): ("Cycle windows backwards", _W),
    ("wm", "switch-applications"): ("Switch applications", _W),
    ("wm", "switch-applications-backward"): ("Switch applications backwards", _W),
    ("wm", "switch-group"): ("Cycle windows of the same app", _W),
    ("wm", "switch-group-backward"): ("Cycle windows of the same app backwards", _W),
    ("wm", "switch-panels"): ("Switch system controls", _W),
    ("wm", "switch-panels-backward"): ("Switch system controls backwards", _W),
    ("wm", "cycle-windows"): ("Cycle windows directly", _W),
    ("wm", "cycle-windows-backward"): ("Cycle windows directly backwards", _W),
    ("wm", "show-desktop"): ("Show desktop", _W),
    ("wm", "activate-window-menu"): ("Window menu", _W),
    ("wm", "toggle-above"): ("Always on top", _W),
    ("wm", "move-to-monitor-left"): ("Move window to left monitor", _W),
    ("wm", "move-to-monitor-right"): ("Move window to right monitor", _W),
    ("wm", "move-to-monitor-up"): ("Move window to upper monitor", _W),
    ("wm", "move-to-monitor-down"): ("Move window to lower monitor", _W),
    ("wm", "switch-to-workspace-left"): ("Previous workspace", _WS),
    ("wm", "switch-to-workspace-right"): ("Next workspace", _WS),
    ("wm", "switch-to-workspace-up"): ("Workspace above", _WS),
    ("wm", "switch-to-workspace-down"): ("Workspace below", _WS),
    ("wm", "switch-to-workspace-last"): ("Last workspace", _WS),
    ("wm", "move-to-workspace-left"): ("Move window to previous workspace", _WS),
    ("wm", "move-to-workspace-right"): ("Move window to next workspace", _WS),
    ("wm", "move-to-workspace-up"): ("Move window to workspace above", _WS),
    ("wm", "move-to-workspace-down"): ("Move window to workspace below", _WS),
    ("wm", "move-to-workspace-last"): ("Move window to last workspace", _WS),
    ("wm", "panel-run-dialog"): ("Run a command", _A),
    ("wm", "switch-input-source"): ("Switch keyboard layout", _S),
    ("wm", "switch-input-source-backward"): ("Switch keyboard layout backwards", _S),
    # GNOME Shell
    ("shell", "toggle-overview"): ("Activities overview", _A),
    ("shell", "toggle-application-view"): ("Show all apps", _A),
    ("shell", "toggle-message-tray"): ("Notifications", _S),
    ("shell", "toggle-quick-settings"): ("Quick settings", _S),
    ("shell", "focus-active-notification"): ("Focus notification", _S),
    ("shell", "screenshot"): ("Screenshot", _S),
    ("shell", "screenshot-window"): ("Screenshot window", _S),
    ("shell", "show-screenshot-ui"): ("Screenshot tool", _S),
    ("shell", "show-screen-recording-ui"): ("Screen recording", _S),
    # Mutter
    ("mutter", "toggle-tiled-left"): ("Snap window left", _W),
    ("mutter", "toggle-tiled-right"): ("Snap window right", _W),
    ("mutter", "switch-monitor"): ("Switch display mode", _S),
    ("mutter", "rotate-monitor"): ("Rotate display", _S),
    ("mutter", "restore-shortcuts"): ("Restore shortcuts", _S),
    # Media / system keys
    ("media", "screensaver"): ("Lock screen", _S),
    ("media", "logout"): ("Log out", _S),
    ("media", "power"): ("Power off menu", _S),
    ("media", "home"): ("Home folder", _A),
    ("media", "www"): ("Web browser", _A),
    ("media", "email"): ("Email", _A),
    ("media", "calculator"): ("Calculator", _A),
    ("media", "search"): ("Search", _A),
    ("media", "terminal"): ("Terminal", _A),
    ("media", "control-center"): ("Settings", _A),
    ("media", "help"): ("Help", _A),
    ("media", "volume-up"): ("Volume up", _S),
    ("media", "volume-down"): ("Volume down", _S),
    ("media", "volume-mute"): ("Mute", _S),
    ("media", "mic-mute"): ("Mute microphone", _S),
    ("media", "play"): ("Play / pause", _S),
    ("media", "pause"): ("Pause", _S),
    ("media", "stop"): ("Stop playback", _S),
    ("media", "next"): ("Next track", _S),
    ("media", "previous"): ("Previous track", _S),
    ("media", "magnifier"): ("Zoom on / off", _S),
    ("media", "magnifier-zoom-in"): ("Zoom in", _S),
    ("media", "magnifier-zoom-out"): ("Zoom out", _S),
    ("media", "screenreader"): ("Screen reader on / off", _S),
    ("media", "on-screen-keyboard"): ("On-screen keyboard on / off", _S),
    # Forge (tiling)
    ("forge", "window-focus-left"): ("Focus window left", _T),
    ("forge", "window-focus-right"): ("Focus window right", _T),
    ("forge", "window-focus-up"): ("Focus window above", _T),
    ("forge", "window-focus-down"): ("Focus window below", _T),
    ("forge", "window-swap-left"): ("Swap window left", _T),
    ("forge", "window-swap-right"): ("Swap window right", _T),
    ("forge", "window-swap-up"): ("Swap window up", _T),
    ("forge", "window-swap-down"): ("Swap window down", _T),
    ("forge", "window-move-left"): ("Move window left", _T),
    ("forge", "window-move-right"): ("Move window right", _T),
    ("forge", "window-move-up"): ("Move window up", _T),
    ("forge", "window-move-down"): ("Move window down", _T),
    ("forge", "con-split-layout-toggle"): ("Toggle split direction", _T),
    ("forge", "con-split-horizontal"): ("Split horizontally", _T),
    ("forge", "con-split-vertical"): ("Split vertically", _T),
    ("forge", "con-stacked-layout-toggle"): ("Stacked group on / off", _T),
    ("forge", "con-tabbed-layout-toggle"): ("Tabbed group on / off", _T),
    ("forge", "con-tabbed-showtab-decoration-toggle"): ("Show / hide tab bar", _T),
    ("forge", "window-toggle-float"): ("Float / tile window", _T),
    ("forge", "window-toggle-always-float"): ("Always float this app", _T),
    ("forge", "workspace-active-tile-toggle"): ("Workspace tiled ↔ floating", _T),
    ("forge", "window-resize-left-increase"): ("Grow left edge", _T),
    ("forge", "window-resize-left-decrease"): ("Shrink left edge", _T),
    ("forge", "window-resize-right-increase"): ("Grow right edge", _T),
    ("forge", "window-resize-right-decrease"): ("Shrink right edge", _T),
    ("forge", "window-resize-top-increase"): ("Grow top edge", _T),
    ("forge", "window-resize-top-decrease"): ("Shrink top edge", _T),
    ("forge", "window-resize-bottom-increase"): ("Grow bottom edge", _T),
    ("forge", "window-resize-bottom-decrease"): ("Shrink bottom edge", _T),
    ("forge", "window-gap-size-increase"): ("Bigger gaps", _T),
    ("forge", "window-gap-size-decrease"): ("Smaller gaps", _T),
    ("forge", "focus-border-toggle"): ("Focus border on / off", _T),
    ("forge", "prefs-open"): ("Forge preferences", _T),
    ("forge", "prefs-tiling-toggle"): ("Forge tiling on / off", _T),
    ("forge", "window-swap-last-active"): ("Swap with last window", _T),
}

_PATTERNS: list[tuple[str, re.Pattern, str, str]] = [
    ("wm", re.compile(r"switch-to-workspace-(\d+)"), "Go to workspace {n}", _WS),
    ("wm", re.compile(r"move-to-workspace-(\d+)"), "Move window to workspace {n}", _WS),
    ("dock", re.compile(r"app-hotkey-(\d+)"), "Open dock app {n}", _A),
    ("shell", re.compile(r"switch-to-application-(\d+)"), "Open dock app {n}", _A),
    ("shell", re.compile(r"open-new-window-application-(\d+)"), "New window of dock app {n}", _A),
    ("mutter", re.compile(r"switch-to-session-(\d+)"), "Switch to virtual terminal {n}", _S),
]

_DEFAULT_GROUP = {"forge": _T, "media": _S, "custom": "Custom"}


def humanize(key: str) -> str:
    text = key.replace("-", " ").replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def describe(source: str, key: str, name: Optional[str] = None) -> tuple[str, str]:
    if source == "custom":
        return (name or humanize(key.rstrip("/").rsplit("/", 1)[-1]), "Custom")
    known = CATALOG.get((source, key))
    if known:
        return known
    for src, pattern, template, group in _PATTERNS:
        match = pattern.fullmatch(key)
        if src == source and match:
            return (template.format(n=match.group(1)), group)
    return (humanize(key), _DEFAULT_GROUP.get(source, "Other"))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_catalog.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add spark_menu/keymap/catalog.py tests/test_catalog.py
git commit -m "feat: describe and group shortcut keys

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Entry model (display keys, filtering, grouping, load)

**Files:**
- Create: `spark_menu/keymap/model.py`, `tests/test_model.py`

**Interfaces:**
- Consumes: `Raw`, `read_all`, `tiling_active`, `gsettings_runner`, `STATE_FILE`, `Runner` (Task 1); `describe`, `GROUP_ORDER` (Task 2)
- Produces:
  - `@dataclass(frozen=True) Entry(description: str, group: str, accels: tuple[str, ...], display: tuple[str, ...], source: str, key: str, active: bool = True)`
  - `accel_to_display(accel: str) -> str`
  - `build_entries(raws: list[Raw], tiling_on: bool) -> list[Entry]`
  - `filter_entries(entries: list[Entry], query: str) -> list[Entry]`
  - `group_entries(entries: list[Entry]) -> list[tuple[str, list[Entry]]]`
  - `load(run: Runner = gsettings_runner, state_file: str = STATE_FILE) -> tuple[list[Entry], list[str], bool]`: returns `(entries, notes, tiling_on)`

- [ ] **Step 1: Write the failing tests**

`tests/test_model.py`:

```python
from spark_menu.keymap.model import (
    Entry, accel_to_display, build_entries, filter_entries, group_entries, load,
)
from spark_menu.keymap.sources import Raw
from tests.fakes import fake_runner


def test_accel_to_display():
    assert accel_to_display("<Shift><Super>Left") == "SUPER + SHIFT + ←"
    assert accel_to_display("<Super>w") == "SUPER + W"
    assert accel_to_display("<Primary><Shift>d") == "CTRL + SHIFT + D"
    assert accel_to_display("<Control><Alt>Right") == "CTRL + ALT + →"
    assert accel_to_display("<Alt><Super>f") == "SUPER + ALT + F"
    assert accel_to_display("<Super>minus") == "SUPER + -"
    assert accel_to_display("<Shift><Super>equal") == "SUPER + SHIFT + ="
    assert accel_to_display("<Super>Return") == "SUPER + RETURN"
    assert accel_to_display("<Super>Page_Up") == "SUPER + PAGE UP"
    assert accel_to_display("<Super>Period") == "SUPER + ."
    assert accel_to_display("<Alt>F4") == "ALT + F4"
    assert accel_to_display("XF86AudioRaiseVolume") == "XF86AudioRaiseVolume"
    assert accel_to_display("<Super>Up") == "SUPER + ↑"
    assert accel_to_display("<Super>Down") == "SUPER + ↓"
    assert accel_to_display("<Super>Tab") == "SUPER + TAB"
    assert accel_to_display("<Super>space") == "SUPER + SPACE"


def test_build_entries_drops_empty_and_keeps_multi_combo():
    raws = [
        Raw("wm", "close", ("<Super>w", "<Alt>F4")),
        Raw("wm", "minimize", ()),
    ]
    entries = build_entries(raws, tiling_on=True)
    assert len(entries) == 1
    assert entries[0].description == "Close window"
    assert entries[0].display == ("SUPER + W", "ALT + F4")
    assert entries[0].group == "Windows"


def test_forge_inactive_when_tiling_off():
    raws = [Raw("forge", "window-swap-left", ("<Shift><Super>Left",)), Raw("wm", "close", ("<Super>w",))]
    off = {e.key: e for e in build_entries(raws, tiling_on=False)}
    assert off["window-swap-left"].active is False
    assert off["close"].active is True
    on = {e.key: e for e in build_entries(raws, tiling_on=True)}
    assert on["window-swap-left"].active is True


def test_custom_entries_use_name():
    raws = [Raw("custom", "/p/voxtype/", ("<Primary><Shift>d",), name="Voxtype dictation", command="x")]
    (entry,) = build_entries(raws, tiling_on=False)
    assert (entry.description, entry.group) == ("Voxtype dictation", "Custom")


def _sample():
    return build_entries(
        [
            Raw("forge", "window-swap-left", ("<Shift><Super>Left",)),
            Raw("forge", "window-focus-left", ("<Super>Left",)),
            Raw("wm", "close", ("<Super>w",)),
            Raw("wm", "switch-to-workspace-2", ("<Super>2",)),
            Raw("wm", "some-new-thing", ("<Super>F12",)),
        ],
        tiling_on=True,
    )


def test_filter_by_description_and_keys():
    entries = _sample()
    assert [e.key for e in filter_entries(entries, "swap")] == ["window-swap-left"]
    assert [e.key for e in filter_entries(entries, "super shift")] == ["window-swap-left"]
    assert {e.key for e in filter_entries(entries, "←")} == {"window-swap-left", "window-focus-left"}
    assert [e.key for e in filter_entries(entries, "WORKSPACE")] == ["switch-to-workspace-2"]
    assert len(filter_entries(entries, "")) == len(entries)
    assert filter_entries(entries, "nothing-matches-this") == []


def test_group_entries_order_and_skips_empty():
    groups = group_entries(_sample())
    assert [name for name, _ in groups] == ["Tiling", "Windows", "Workspaces", "Other"]
    assert [e.description for e in groups[0][1]] == ["Focus window left", "Swap window left"]


def test_load_end_to_end(tmp_path):
    table = {
        ("list-recursively", "org.gnome.desktop.wm.keybindings"):
            "org.gnome.desktop.wm.keybindings close ['<Super>w']",
        ("get", "org.gnome.shell", "enabled-extensions"): "['forge@jmmaranan.com']",
    }
    state = tmp_path / "active"
    state.write_text("")
    entries, notes, tiling_on = load(fake_runner(table), str(state))
    assert tiling_on is True
    assert [e.description for e in entries] == ["Close window"]
    assert "Forge not installed — tiling shortcuts not shown" in notes
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_model.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'spark_menu.keymap.model'`

- [ ] **Step 3: Write the implementation**

`spark_menu/keymap/model.py`:

```python
"""Shortcut entries ready for display: readable keys, groups, search."""

from __future__ import annotations

from dataclasses import dataclass

from .catalog import GROUP_ORDER, describe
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


def build_entries(raws: list[Raw], tiling_on: bool) -> list[Entry]:
    entries = []
    for raw in raws:
        if not raw.accels:
            continue
        description, group = describe(raw.source, raw.key, raw.name)
        entries.append(Entry(
            description=description,
            group=group,
            accels=raw.accels,
            display=tuple(accel_to_display(a) for a in raw.accels),
            source=raw.source,
            key=raw.key,
            active=tiling_on or raw.source != "forge",
        ))
    entries.sort(key=lambda e: (GROUP_ORDER.index(e.group), e.description.lower()))
    return entries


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


def load(run: Runner = gsettings_runner, state_file: str = STATE_FILE) -> tuple[list[Entry], list[str], bool]:
    raws, notes = read_all(run)
    tiling_on = tiling_active(run, state_file)
    return build_entries(raws, tiling_on), notes, tiling_on
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest -v`
Expected: all tests in `test_sources.py`, `test_catalog.py`, `test_model.py` pass (20 passed)

- [ ] **Step 5: Commit**

```bash
git add spark_menu/keymap/model.py tests/test_model.py
git commit -m "feat: shortcut entries with readable keys, search and grouping

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: CLI and `keys --print`

**Files:**
- Create: `spark_menu/cli.py`, `bin/spark-menu`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `Entry`, `group_entries`, `load` (Task 3)
- Produces:
  - `print_cheatsheet(entries: list[Entry], notes: list[str], tiling_on: bool, out: TextIO) -> None`
  - `main(argv: Optional[list[str]] = None) -> int`
  - `bin/spark-menu` executable
  - Task 5 must provide `spark_menu.app.window.run_app() -> int` (imported lazily here)

- [ ] **Step 1: Write the failing tests**

`tests/test_cli.py`:

```python
import io
import subprocess
import sys
from pathlib import Path

from spark_menu.cli import print_cheatsheet
from spark_menu.keymap.model import build_entries
from spark_menu.keymap.sources import Raw

ROOT = Path(__file__).resolve().parent.parent


def test_print_cheatsheet_format():
    entries = build_entries(
        [
            Raw("forge", "window-swap-left", ("<Shift><Super>Left",)),
            Raw("wm", "close", ("<Super>w", "<Alt>F4")),
        ],
        tiling_on=False,
    )
    out = io.StringIO()
    print_cheatsheet(entries, ["Some note"], False, out)
    text = out.getvalue()
    assert text.splitlines()[0] == "Tiling: OFF"
    assert "== Tiling ==" in text
    assert "== Windows ==" in text
    assert "Swap window left" in text and "SUPER + SHIFT + ←" in text and "(tiling off)" in text
    assert "SUPER + W  |  ALT + F4" in text
    assert text.rstrip().endswith("note: Some note")


def test_bin_print_runs_against_live_gsettings():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "spark-menu"), "keys", "--print"],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.startswith("Tiling: ")
    assert "== Windows ==" in proc.stdout


def test_usage_error_exit_code():
    proc = subprocess.run([sys.executable, str(ROOT / "bin" / "spark-menu"), "bogus"],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_cli.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'spark_menu.cli'`

- [ ] **Step 3: Write the implementation**

`spark_menu/cli.py`:

```python
"""`spark-menu` command line."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Optional, TextIO

from .keymap.model import Entry, group_entries, load


def print_cheatsheet(entries: list[Entry], notes: list[str], tiling_on: bool, out: TextIO) -> None:
    print(f"Tiling: {'ON' if tiling_on else 'OFF'}", file=out)
    for name, items in group_entries(entries):
        print(f"\n== {name} ==", file=out)
        for e in items:
            suffix = "  (tiling off)" if not e.active else ""
            print(f"  {e.description:<44} {'  |  '.join(e.display)}{suffix}", file=out)
    if notes:
        print("", file=out)
        for note in notes:
            print(f"note: {note}", file=out)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="spark-menu", description="Spark Menu")
    sub = parser.add_subparsers(dest="command", required=True)
    keys = sub.add_parser("keys", help="show every live keyboard shortcut")
    keys.add_argument("--print", action="store_true", help="print to the terminal instead of opening a window")
    args = parser.parse_args(argv)

    if args.command == "keys":
        if args.print:
            entries, notes, tiling_on = load()
            print_cheatsheet(entries, notes, tiling_on, sys.stdout)
            return 0
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            print("spark-menu: no display; use `spark-menu keys --print`", file=sys.stderr)
            return 1
        try:
            from .app.window import run_app
        except (ImportError, ValueError) as exc:
            print(f"spark-menu: GTK 4 / libadwaita unavailable ({exc}); use `spark-menu keys --print`",
                  file=sys.stderr)
            return 1
        return run_app()
    return 2
```

`bin/spark-menu`:

```python
#!/usr/bin/env python3
"""Entry point. Works from the repo or through a ~/.local/bin symlink."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)

from spark_menu.cli import main  # noqa: E402

sys.exit(main())
```

```bash
chmod +x bin/spark-menu
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest -v`
Expected: all pass (23 passed)

- [ ] **Step 5: Eyeball live output**

Run: `bin/spark-menu keys --print | head -40`
Expected: `Tiling: OFF` first, then groups. While tiling is off, Tiling rows show Forge's stored keys with `(tiling off)`.

- [ ] **Step 6: Commit**

```bash
git add spark_menu/cli.py bin/spark-menu tests/test_cli.py
git commit -m "feat: spark-menu CLI with keys --print

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: The GTK window

**Files:**
- Create: `spark_menu/app/window.py`

**Interfaces:**
- Consumes: `load`, `filter_entries`, `group_entries`, `Entry` (Task 3)
- Produces: `run_app() -> int`, `APP_ID = "dev.spark.Menu"`

GTK is checked by running the window, not by unit tests. The logic it uses is already tested in Task 3.

- [ ] **Step 1: Write the window**

`spark_menu/app/window.py`:

```python
"""Spark Menu window: searchable list of every live shortcut."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from ..keymap.model import Entry, filter_entries, group_entries, load  # noqa: E402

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
"""


def _keys_box(entry: Entry) -> Gtk.Box:
    box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
    for i, combo in enumerate(entry.display):
        if i:
            box.append(Gtk.Label(label="or", css_classes=["dim-label"]))
        for j, part in enumerate(combo.split(" + ")):
            if j:
                box.append(Gtk.Label(label="+", css_classes=["dim-label"]))
            box.append(Gtk.Label(label=part, css_classes=["keycap"]))
    return box


class KeysWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Spark Menu — Keybindings",
                         default_width=900, default_height=700)
        self.entries, self.notes, self.tiling_on = load()
        self._groups: list[Adw.PreferencesGroup] = []

        self.search = Gtk.SearchEntry(
            placeholder_text="Search shortcuts — e.g. swap, super shift, workspace", hexpand=True)
        self.search.connect("search-changed", lambda *_: self._render())
        self.search.connect("stop-search", lambda *_: self.close())

        status = Gtk.Label(label=f"Tiling: {'ON' if self.tiling_on else 'OFF'}")
        if not self.tiling_on:
            status.add_css_class("dim-label")

        header = Adw.HeaderBar()
        header.set_title_widget(self.search)
        header.pack_end(status)

        self.page = Adw.PreferencesPage(vexpand=True)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body.append(self.page)
        if self.notes:
            notes = Gtk.Label(label="\n".join(self.notes), xalign=0, wrap=True,
                              css_classes=["dim-label", "caption", "notes"])
            body.append(notes)

        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.set_content(body)
        self.set_content(view)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

        self._render()
        self.search.grab_focus()

    def _on_key(self, _ctrl, keyval, _code, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _render(self) -> None:
        for group in self._groups:
            self.page.remove(group)
        self._groups = []
        shown = filter_entries(self.entries, self.search.get_text())
        for name, items in group_entries(shown):
            group = Adw.PreferencesGroup(title=name)
            for entry in items:
                row = Adw.ActionRow(title=GLib.markup_escape_text(entry.description))
                if not entry.active:
                    row.set_subtitle("tiling off")
                    row.add_css_class("inactive")
                row.add_suffix(_keys_box(entry))
                group.add(row)
            self.page.add(group)
            self._groups.append(group)
        if not self._groups:
            empty = Adw.PreferencesGroup(title="No shortcuts match")
            self.page.add(empty)
            self._groups.append(empty)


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
        window = self.props.active_window or KeysWindow(self)
        window.present()


def run_app() -> int:
    return SparkMenuApp().run([])
```

- [ ] **Step 2: Launch it and screenshot**

```bash
bin/spark-menu keys &
APP=$!
sleep 2
gnome-screenshot -w -f /tmp/claude-1000/-home-h/c772e3d0-bc07-4a43-bdab-fb92c57ba518/scratchpad/spark-menu-window.png
```

Read the PNG. Expected: window titled "Spark Menu — Keybindings", search box focused in the header, "Tiling: OFF" at the right, groups starting with Tiling (dimmed rows, "tiling off" subtitles), key caps on the right of each row.

- [ ] **Step 3: Single instance**

Run: `bin/spark-menu keys; echo "exit=$?"` while the first one is still open.
Expected: returns immediately with `exit=0`, and there is still only one window (`xwininfo -root -tree | grep -c "Spark Menu"` prints `1`). Then close it with `kill $APP`.

- [ ] **Step 4: Search and Escape (manual, user at the desktop)**

Open with `bin/spark-menu keys`, type `swap`: only the "Swap window …" rows stay, under Tiling. Clear it and type `super shift`: only combos with both modifiers stay. Press Escape: the window closes.

- [ ] **Step 5: Run the test suite again and commit**

```bash
python3 -m pytest -q
git add spark_menu/app/window.py
git commit -m "feat: GTK4 keybinding cheat sheet window

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Install, SUPER+K, omarchy-tiling hook, DGX kit step 10

**Files:**
- Create: `install.sh`, `README.md`
- Modify: `/home/h/.local/bin/omarchy-tiling` (`cmd_keys`), and copy it to `/home/h/Butcher/DGX-SetUp/09-omarchy-tiling/omarchy-tiling`
- Create: `/home/h/Butcher/DGX-SetUp/10-spark-menu/README-DGX.md`, `/home/h/Butcher/DGX-SetUp/10-spark-menu/spark-menu.bundle`
- Modify: `/home/h/Butcher/DGX-SetUp/README.md` (table row), `/home/h/Butcher/DGX-SetUp/CLAUDE.md` (step range)

**Interfaces:**
- Consumes: `bin/spark-menu keys` (Tasks 4–5)
- Produces: `~/.local/bin/spark-menu` symlink; GNOME custom keybinding at `/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/spark-menu-keys/` with binding `<Super>k`

- [ ] **Step 1: Write install.sh**

`install.sh`:

```bash
#!/usr/bin/env bash
# Install Spark Menu: ~/.local/bin/spark-menu + SUPER+K. Adds nothing to autostart.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MEDIA=org.gnome.settings-daemon.plugins.media-keys
KB_PATH=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/spark-menu-keys/

chmod +x "$REPO/bin/spark-menu"
mkdir -p "$HOME/.local/bin"
ln -sfn "$REPO/bin/spark-menu" "$HOME/.local/bin/spark-menu"

list=$(gsettings get $MEDIA custom-keybindings)
if [[ $list != *"$KB_PATH"* ]]; then
  if [[ $list == "@as []" || $list == "[]" ]]; then list="['$KB_PATH']"
  else list="${list%]}, '$KB_PATH']"; fi
  gsettings set $MEDIA custom-keybindings "$list"
fi
kb="$MEDIA.custom-keybinding:$KB_PATH"
gsettings set "$kb" name "Spark Menu: keybindings"
gsettings set "$kb" command "$HOME/.local/bin/spark-menu keys"
gsettings set "$kb" binding "<Super>k"

echo "Installed. SUPER+K or 'spark-menu keys' opens the cheat sheet; 'spark-menu keys --print' prints it."
```

- [ ] **Step 2: Run it and verify**

```bash
bash install.sh
bash install.sh   # second run must not duplicate the path
gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings
readlink ~/.local/bin/spark-menu
spark-menu keys --print | grep -i "spark menu"
```

Expected: `spark-menu-keys` appears exactly once in the list, next to `voxtype`. The symlink points to `/home/h/projects/spark-menu/bin/spark-menu`. `--print` shows `Spark Menu: keybindings   SUPER + K` under Custom.

- [ ] **Step 3: Check `omarchy-tiling on/off` keeps SUPER+K (read-only check)**

Do **not** run `omarchy-tiling on` here. That is the user's call, and it fails until GNOME Shell has reloaded Forge. `on` appends its terminal path to `custom-keybindings`, and `off` restores the snapshot taken at `on` time. That snapshot is taken after `install.sh`, so it contains `spark-menu-keys`. Prove it with a dry snapshot (it only reads settings):

```bash
bash -c 'source <(sed "/^case/,\$d" ~/.local/bin/omarchy-tiling); snapshot; grep custom-keybindings "$SNAPSHOT"; rm -f "$SNAPSHOT"'
```

Expected: the printed `custom-keybindings` line contains `spark-menu-keys`.

- [ ] **Step 4: Route `omarchy-tiling keys` to the window**

In `/home/h/.local/bin/omarchy-tiling`, replace the first line of `cmd_keys()`:

```bash
cmd_keys() {
  cat <<'EOF'
```

with:

```bash
cmd_keys() {
  if command -v spark-menu >/dev/null 2>&1 && [[ -n ${DISPLAY:-}${WAYLAND_DISPLAY:-} ]]; then
    exec spark-menu keys
  fi
  cat <<'EOF'
```

Add `  SUPER+K               this cheat sheet (Spark Menu)` as the first line of the heredoc list. Then:

```bash
bash -n ~/.local/bin/omarchy-tiling
cp ~/.local/bin/omarchy-tiling ~/Butcher/DGX-SetUp/09-omarchy-tiling/omarchy-tiling
cmp ~/.local/bin/omarchy-tiling ~/Butcher/DGX-SetUp/09-omarchy-tiling/omarchy-tiling && echo synced
```

- [ ] **Step 5: README.md in the repo**

`README.md`:

```markdown
# Spark Menu

Keyboard-driven menu for the DGX Spark's GNOME desktop, after Omarchy's
`SUPER+K` / `SUPER+SPACE` menus. v1 is the **keybinding cheat sheet**: every
live shortcut (GNOME, Forge tiling, custom, dock), grouped and searchable.

    bash install.sh            # ~/.local/bin/spark-menu + SUPER+K (no autostart)
    spark-menu keys            # window   (or SUPER+K, or `omarchy-tiling keys`)
    spark-menu keys --print    # terminal
    python3 -m pytest          # tests (needs python3-pytest)

Layout: `spark_menu/keymap/` reads and describes shortcuts (no GTK);
`spark_menu/app/` is the GTK4/libadwaita window. Specs and plans live in
`docs/superpowers/`.

Next: (B) keybinding manager (edit, conflicts), (C) `SUPER+SPACE` launcher.
Note: GNOME binds `SUPER+SPACE` to keyboard-layout switching today.
```

- [ ] **Step 6: Commit the repo**

```bash
git add install.sh README.md
git commit -m "feat: installer with SUPER+K, README

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 7: DGX kit step 10**

```bash
K=~/Butcher/DGX-SetUp/10-spark-menu
mkdir -p $K
git -C ~/projects/spark-menu bundle create $K/spark-menu.bundle --all
git bundle verify $K/spark-menu.bundle
```

`/home/h/Butcher/DGX-SetUp/10-spark-menu/README-DGX.md`:

```markdown
# Step 10 — Spark Menu (keybinding cheat sheet)

Built 2026-11-28 on the Spark. Own GTK4/libadwaita app (Python) that lists
every live keyboard shortcut, grouped and searchable. Modelled on Omarchy's
`SUPER+K`. Pairs with step 9 (`omarchy-tiling keys` opens it).

| Path | What |
|---|---|
| `spark-menu.bundle` | the whole git repo (`git clone` works on it) |

Live repo on the Spark: `~/projects/spark-menu`. Refresh this bundle after changes:
`git -C ~/projects/spark-menu bundle create ~/Butcher/DGX-SetUp/10-spark-menu/spark-menu.bundle --all`

## Install (fresh box)

    sudo apt-get install -y python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 python3-pytest
    git clone ~/Butcher/DGX-SetUp/10-spark-menu/spark-menu.bundle ~/projects/spark-menu
    bash ~/projects/spark-menu/install.sh

Adds `~/.local/bin/spark-menu` and the GNOME shortcut **SUPER+K**. Nothing at login.

## Use

    spark-menu keys            # window (SUPER+K)
    spark-menu keys --print    # terminal

## Verify

    cd ~/projects/spark-menu && python3 -m pytest -q
    spark-menu keys --print | head
    gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings   # contains spark-menu-keys
```

Add this row after step 9 in `/home/h/Butcher/DGX-SetUp/README.md`'s table:

```markdown
| 10 | [`10-spark-menu/`](10-spark-menu/) | **Spark Menu**: own GTK4 app, `SUPER+K` cheat sheet of every live shortcut (grouped, searchable). Repo bundled; `install.sh` adds the key, no autostart | 9 (optional) |
```

In `/home/h/Butcher/DGX-SetUp/CLAUDE.md`, change `in order 01 → 09.` to `in order 01 → 10.`

- [ ] **Step 8: Final verification**

```bash
cd ~/projects/spark-menu && python3 -m pytest -q
spark-menu keys --print | head -5
omarchy-tiling status
git log --oneline
```

Expected: all tests pass, the cheat sheet prints, tiling is `off`, and there are 8 commits (spec, plan, and Tasks 1, 2, 3, 4, 5, 6). Then ask the user to press **SUPER+K** on the desktop and confirm the window opens. Also ask them to try it once with `omarchy-tiling on` to see the Tiling rows light up.
