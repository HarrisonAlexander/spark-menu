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
    ("forge", "con-split-layout-toggle"): ("Flip group side-by-side ↔ stacked", _T),
    ("forge", "con-split-horizontal"): ("Split tile: new terminal beside", _T),
    ("forge", "con-split-vertical"): ("Split tile: new terminal below", _T),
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

_MEDIA_VARIANTS = {"-static": "", "-quiet": " (quiet)", "-precise": " (fine)"}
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
    if source == "media":
        base, labels, stripped = key, "", True
        while stripped:  # real keys chain suffixes, e.g. volume-up-quiet-static
            stripped = False
            for suffix, label in _MEDIA_VARIANTS.items():
                if base.endswith(suffix):
                    base, labels, stripped = base[:-len(suffix)], label + labels, True
        variant = CATALOG.get((source, base)) if base != key else None
        if variant:
            return (variant[0] + labels, variant[1])
    for src, pattern, template, group in _PATTERNS:
        match = pattern.fullmatch(key)
        if src == source and match:
            return (template.format(n=match.group(1)), group)
    return (humanize(key), _DEFAULT_GROUP.get(source, "Other"))
