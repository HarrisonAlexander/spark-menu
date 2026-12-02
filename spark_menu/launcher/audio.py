"""Speaker connection state and output volume: parsing and commands. No GTK, no Gio."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from typing import Callable, Optional

SINK = "@DEFAULT_AUDIO_SINK@"
STEP = 5                                      # percent per Left / Right press


@dataclass(frozen=True)
class Volume:
    percent: int                              # 0..100
    muted: bool
    name: str = ""                            # output device, e.g. "JBL Go 4"

    @property
    def tag(self) -> str:
        return "MUTED" if self.muted else f"{self.percent}%"


def parse_connected(status: Optional[str]) -> Optional[bool]:
    """`bluetooth status jbl` output -> connected? None if it can't tell."""
    if not status:
        return None
    match = re.search(r"Connected:\s*(yes|no)", status)
    return None if match is None else match.group(1) == "yes"


def parse_volume(text: Optional[str]) -> Optional[tuple[int, bool]]:
    """`wpctl get-volume` output ("Volume: 0.82 [MUTED]") -> (percent, muted)."""
    match = re.search(r"Volume:\s*([0-9.]+)", text or "")
    if match is None:
        return None
    return max(0, min(100, round(float(match.group(1)) * 100))), "[MUTED]" in text


def parse_sink_name(text: Optional[str]) -> str:
    """`wpctl inspect` output -> node.description (or node.nick)."""
    for key in ("node.description", "node.nick"):
        match = re.search(rf'{re.escape(key)}\s*=\s*"([^"]*)"', text or "")
        if match:
            return match.group(1)
    return ""


def clamp(percent: int) -> int:
    return max(0, min(100, int(percent)))


def set_volume_command(percent: int) -> tuple:
    return ("wpctl", "set-volume", SINK, f"{clamp(percent)}%")


def mute_command(muted: bool) -> tuple:
    return ("wpctl", "set-mute", SINK, "1" if muted else "0")


SOUND_SETTINGS = ("gnome-control-center", "sound")

Runner = Callable[[list], Optional[str]]


def run_quiet(argv: list, timeout: float = 2.0) -> Optional[str]:
    """stdout of argv, or None if it fails, is missing or is slow."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def read_volume(run: Runner = run_quiet) -> Optional[Volume]:
    level = parse_volume(run(["wpctl", "get-volume", SINK]))
    if level is None:
        return None
    return Volume(level[0], level[1], parse_sink_name(run(["wpctl", "inspect", SINK])))


def read_speaker(bluetooth: Optional[str], run: Runner = run_quiet) -> Optional[bool]:
    if bluetooth is None:
        return None
    return parse_connected(run([bluetooth, "status", "jbl"]))
