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
    schema: str = ""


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
    bare = schema.split(":", 1)[0]
    for line in out.splitlines():
        parts = line.split(" ", 2)
        if len(parts) != 3 or parts[0] != bare:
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
        if binding is None:
            print(f"spark-menu: custom shortcut {path} has no binding", file=sys.stderr)
        accels = _clean([binding]) if isinstance(binding, str) else ()
        raws.append(Raw("custom", path, accels,
                        name=str(values.get("name") or path), command=str(values.get("command") or ""),
                        schema=f"{CUSTOM_SCHEMA}:{path}"))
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
            raws.append(Raw(source, key, _clean(value), schema=schema))
        if source == "media":
            paths = values.get("custom-keybindings")
            raws.extend(_custom(run, paths if isinstance(paths, list) else []))

    dock = _list_recursively(run, DOCK_SCHEMA)
    if dock is None:
        notes.append("Ubuntu dock settings not found — dock hotkeys not shown")
    elif dock.get("hot-keys") is True:
        # The dock owns <Super>N; Ubuntu's stock shell binding would be a duplicate row.
        raws = [r for r in raws if not (r.source == "shell" and r.key.startswith("switch-to-application-"))]
        for key in sorted(dock):
            value = dock[key]
            if key.startswith("app-hotkey-") and isinstance(value, list):
                raws.append(Raw("dock", key, _clean(value), schema=DOCK_SCHEMA))
    return raws, notes


def tiling_active(run: Runner = gsettings_runner, state_file: str = STATE_FILE) -> bool:
    if not os.path.exists(state_file):
        return False
    enabled = run(["get", "org.gnome.shell", "enabled-extensions"])
    if enabled is None:
        return False
    value = parse_value(enabled)
    return isinstance(value, list) and FORGE_UUID in value
