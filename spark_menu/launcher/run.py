"""Starting what the user picked, and reporting failures. No GTK, no Gio."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Callable

Notify = Callable[[str], None]


def notify_send(message: str, popen=subprocess.Popen) -> None:
    """Desktop notification; stderr if notify-send isn't available."""
    try:
        popen(["notify-send", "Spark Menu", message], start_new_session=True,
              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        print(f"spark-menu: {message}", file=sys.stderr)


def run_command(argv: tuple, wait: bool, notify: Notify = notify_send, popen=subprocess.Popen) -> bool:
    """Start argv in its own session. With wait, wait for it and notify on failure.

    Returns True if it started (and, when waited for, exited 0).
    """
    name = os.path.basename(argv[0]) if argv and argv[0] else "command"
    label = " ".join([name, *[str(a) for a in argv[1:]]])
    if not argv or not argv[0]:
        notify(f"{label}: not installed")
        return False
    try:
        proc = popen(list(argv), start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE if wait else subprocess.DEVNULL,
                     text=True)
    except OSError as exc:
        notify(f"{label} failed: {exc.strerror or exc}")
        return False
    if not wait:
        return True
    _out, err = proc.communicate()
    if proc.returncode != 0:
        lines = [line for line in (err or "").splitlines() if line.strip()]
        notify(f"{label} failed: {lines[0].strip() if lines else f'exit code {proc.returncode}'}")
        return False
    return True
