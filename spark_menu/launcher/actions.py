"""Commands the launcher runs, and where to find them. No GTK, no Gio."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from typing import Callable, Optional

LOCAL_BIN = os.path.expanduser("~/.local/bin")


def resolve(name: str, which: Callable[[str], Optional[str]] = shutil.which, local_bin: str = LOCAL_BIN,
            exists: Callable[[str], bool] = os.path.exists) -> Optional[str]:
    """Full path of a command: PATH first, then ~/.local/bin (SUPER+SPACE may run with a short PATH)."""
    found = which(name)
    if found:
        return found
    candidate = os.path.join(local_bin, name)
    return candidate if exists(candidate) else None


@dataclass(frozen=True)
class Commands:
    spark_menu: str
    spark_tiles: Optional[str]
    bluetooth: Optional[str] = None           # ~/.local/bin/bluetooth (JBL speaker toggle)

    @property
    def keys(self) -> tuple[str, str]:
        return (self.spark_menu, "keys")

    def tiling(self, verb: str) -> tuple:
        return (self.spark_tiles, verb)

    @property
    def speaker_toggle(self) -> tuple:
        return (self.bluetooth, "toggle", "jbl")


def find_commands(which: Callable[[str], Optional[str]] = shutil.which, local_bin: str = LOCAL_BIN,
                  exists: Callable[[str], bool] = os.path.exists) -> Commands:
    spark = resolve("spark-menu", which, local_bin, exists) or "spark-menu"
    tiles = resolve("spark-tiles", which, local_bin, exists) or resolve("omarchy-tiling", which, local_bin, exists)
    return Commands(spark, tiles,
                    resolve("bluetooth", which, local_bin, exists))


DOCK_UUID = "ubuntu-dock@ubuntu.com"
DOCK_DIRS = ("/usr/share/gnome-shell/extensions", os.path.expanduser("~/.local/share/gnome-shell/extensions"))


def dock_command(on: bool) -> tuple:
    return ("gnome-extensions", "enable" if on else "disable", DOCK_UUID)


def dock_state(installed: bool, enabled: list[str], disabled: list[str]) -> Optional[bool]:
    """None = hide the dock toggle; otherwise whether the Ubuntu Dock is ON."""
    if not installed:
        return None
    return DOCK_UUID in enabled and DOCK_UUID not in disabled


def tiling_state(cmds: Commands, active: Callable[[], bool], forge_installed: bool) -> Optional[bool]:
    """None = hide the Tiling menu; otherwise whether tiling is ON."""
    if cmds.spark_tiles is None or not forge_installed:
        return None
    return active()
