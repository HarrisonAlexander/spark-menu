"""Installed desktop apps (Gio), as plain data for the launcher."""

from __future__ import annotations

from typing import Optional

from gi.repository import Gio, GLib

from ..launcher.items import AppData


def installed_apps() -> list[AppData]:
    """The apps GNOME's app grid shows."""
    apps = []
    for info in Gio.AppInfo.get_all():
        if not info.should_show():
            continue
        icon = info.get_icon()
        desktop = isinstance(info, Gio.DesktopAppInfo)
        apps.append(AppData(
            id=info.get_id() or info.get_name(),
            name=info.get_display_name() or info.get_name(),
            icon=icon.to_string() if icon else "",
            generic=(info.get_generic_name() or "") if desktop else "",
            keywords=tuple(info.get_keywords() or ()) if desktop else (),
        ))
    return apps


def launch(app_id: str, context: Optional[Gio.AppLaunchContext] = None) -> Optional[str]:
    """Start an app; returns an error message, or None on success."""
    info = Gio.DesktopAppInfo.new(app_id)
    if info is None:
        return f"{app_id}: app not found"
    try:
        info.launch([], context)
    except GLib.Error as exc:
        return f"{info.get_display_name()} didn't start: {exc.message}"
    return None
