"""The launcher's menu tree. No GTK, no Gio."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, Optional

from .actions import Commands, dock_command
from .audio import SOUND_SETTINGS, Volume, mute_command

LOGOUT_CONFIRM = "Log out? Enter = yes, Esc = no."
REBOOT_CONFIRM = "Reboot the Spark? Enter = yes, Esc = no."
SHUTDOWN_CONFIRM = ("Shut down the Spark? Enter = yes, Esc = no.\n"
                    "You reach the Spark over RustDesk. Once it is off, someone has to press its power button.")
SUSPEND_CONFIRM = ("Suspend the Spark? Enter = yes, Esc = no.\n"
                   "You reach the Spark over RustDesk. While it sleeps, someone may have to wake it at the machine.")


@dataclass(frozen=True)
class AppData:
    id: str
    name: str
    icon: str = ""
    generic: str = ""
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True)
class Item:
    id: str
    label: str
    kind: str                                 # "group" | "action" | "volume" (live slider row)
    icon: str = ""
    tag: str = ""                             # right-hand text, e.g. "SUPER+K", "ON"
    location: str = ""                        # shown in search results, e.g. "App", "System"
    children: tuple["Item", ...] = ()
    command: Optional[tuple] = None           # argv
    app_id: Optional[str] = None              # desktop file id, for apps
    confirm: Optional[str] = None             # ask before running
    keywords: tuple[str, ...] = ()
    wait: bool = False                        # wait for the command; notify if it fails

    def actions(self) -> Iterator["Item"]:
        for child in self.children:
            if child.kind == "group":
                yield from child.actions()
            else:
                yield child


def _app(a: AppData) -> Item:
    return Item(id=f"app:{a.id}", label=a.name, kind="action", icon=a.icon or "application-x-executable",
                location="App", app_id=a.id, keywords=tuple(k for k in (a.generic, *a.keywords) if k))


def _speaker(cmds: Commands, connected: Optional[bool]) -> Item:
    keywords = ("bluetooth", "speaker", "jbl", "audio", "toggle")
    if connected is None:
        label, tag, icon = "JBL speaker: connect / disconnect", "SUPER+B", "audio-speakers-symbolic"
    elif connected:
        label, tag, icon = "Disconnect JBL speaker", "CONNECTED · SUPER+B", "audio-speakers-symbolic"
    else:
        label, tag, icon = "Connect JBL speaker", "OFF · SUPER+B", "bluetooth-disabled-symbolic"
    return Item("speaker", label, "action", icon=icon, tag=tag, location="Bluetooth",
                command=cmds.speaker_toggle, wait=True, keywords=keywords)


def _volume(volume: Volume) -> Item:
    icon = "audio-volume-muted-symbolic" if volume.muted else "audio-volume-high-symbolic"
    slider = Item("system.volume.level", volume.name or "Output", "volume", icon=icon, tag=volume.tag,
                  location="Volume", keywords=("volume", "sound", "audio", "speaker", "louder", "quieter"))
    mute = Item(f"system.volume.{'unmute' if volume.muted else 'mute'}",
                "Unmute" if volume.muted else "Mute", "action",
                icon="audio-volume-high-symbolic" if volume.muted else "audio-volume-muted-symbolic",
                location="Volume", command=mute_command(not volume.muted), wait=True,
                keywords=("volume", "sound", "audio", "silence"))
    settings = Item("system.volume.settings", "Sound settings", "action", icon="preferences-system-sound-symbolic",
                    location="Volume", command=SOUND_SETTINGS, keywords=("volume", "audio", "output", "speaker"))
    return Item("system.volume", "Volume", "group", icon=icon, tag=volume.tag, children=(slider, mute, settings))


def build_tree(apps: list[AppData], tiling: Optional[bool], cmds: Commands, dock: Optional[bool] = None,
               speaker: Optional[bool] = None, volume: Optional[Volume] = None) -> Item:
    top = [
        Item("apps", "Apps", "group", icon="view-app-grid-symbolic",
             children=tuple(_app(a) for a in sorted(apps, key=lambda a: a.name.lower()))),
        Item("keybindings", "Keybindings", "action", icon="preferences-desktop-keyboard-shortcuts-symbolic",
             tag="SUPER+K", location="Spark Menu", command=cmds.keys, keywords=("shortcuts", "keys")),
    ]
    if cmds.bluetooth is not None:
        top.append(_speaker(cmds, speaker))
    if tiling is not None:
        if tiling:
            toggle = Item("tiling.off", "Turn tiling off", "action", icon="view-restore-symbolic",
                          location="Tiling", command=cmds.tiling("off"), wait=True)
        else:
            toggle = Item("tiling.on", "Turn tiling on", "action", icon="view-grid-symbolic",
                          location="Tiling", command=cmds.tiling("on"), wait=True)
        keys = Item("tiling.keys", "Tiling keys", "action", icon="preferences-desktop-keyboard-shortcuts-symbolic",
                    location="Tiling", command=cmds.keys)
        top.append(Item("tiling", "Tiling", "group", icon="view-grid-symbolic", tag="ON" if tiling else "OFF",
                        children=(toggle, keys)))
    system = ()
    if volume is not None:
        system += (_volume(volume),)
    if dock is not None:
        system += (Item(f"system.dock.{'off' if dock else 'on'}", "Hide dock" if dock else "Show dock", "action",
                        icon="view-app-grid-symbolic", tag="ON" if dock else "OFF", location="System",
                        command=dock_command(not dock), wait=True,
                        keywords=("dock", "ubuntu dock", "dash", "taskbar", "panel", "toggle")),)
    system += (
        Item("system.lock", "Lock", "action", icon="system-lock-screen-symbolic", location="System",
             command=("loginctl", "lock-session")),
        Item("system.suspend", "Suspend", "action", icon="weather-clear-night-symbolic", location="System",
             command=("systemctl", "suspend"), confirm=SUSPEND_CONFIRM, keywords=("sleep",)),
        Item("system.logout", "Log out", "action", icon="system-log-out-symbolic", location="System",
             command=("gnome-session-quit", "--logout", "--no-prompt"), confirm=LOGOUT_CONFIRM,
             keywords=("sign out",)),
        Item("system.reboot", "Reboot", "action", icon="system-reboot-symbolic", location="System",
             command=("systemctl", "reboot"), confirm=REBOOT_CONFIRM, keywords=("restart",)),
        Item("system.shutdown", "Shut down", "action", icon="system-shutdown-symbolic", location="System",
             command=("systemctl", "poweroff"), confirm=SHUTDOWN_CONFIRM, keywords=("power off", "poweroff")),
    )
    top.append(Item("system", "System", "group", icon="system-shutdown-symbolic", children=system))
    return Item("root", "Spark Menu", "group", children=tuple(top))
