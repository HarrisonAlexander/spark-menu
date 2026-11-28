"""`spark-menu` command line."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Optional, TextIO

from .keymap.model import Entry, assigned, group_entries, load


def print_cheatsheet(entries: list[Entry], notes: list[str], tiling_on: bool, out: TextIO) -> None:
    print(f"Tiling: {'ON' if tiling_on else 'OFF'}", file=out)
    for name, items in group_entries(assigned(entries)):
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
    sub.add_parser("launch", help="open the SUPER+SPACE launcher")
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
    if args.command == "launch":
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            print("spark-menu: no display; the launcher needs the desktop", file=sys.stderr)
            return 1
        try:
            from .app.launcher import run_launcher
        except (ImportError, ValueError) as exc:
            print(f"spark-menu: GTK 4 / libadwaita unavailable ({exc})", file=sys.stderr)
            return 1
        return run_launcher()
    return 2
