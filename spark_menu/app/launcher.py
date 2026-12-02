"""The SUPER+SPACE launcher: dimmed full-screen overlay with a centred menu box."""

from __future__ import annotations

import os
import subprocess
import threading
import time
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Graphene", "1.0")

from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk  # noqa: E402

from ..keymap.sources import FORGE_SCHEMADIR, tiling_active  # noqa: E402
from ..launcher.audio import STEP, clamp, mute_command, read_speaker, read_volume, set_volume_command  # noqa: E402
from ..launcher.actions import DOCK_DIRS, DOCK_UUID, dock_state, find_commands, tiling_state  # noqa: E402
from ..launcher.confirm import CONFIRM_DELAY, EnterGate  # noqa: E402
from ..launcher.items import Item, build_tree  # noqa: E402
from ..launcher.nav import Nav  # noqa: E402
from ..launcher.run import notify_send, run_command  # noqa: E402
from .apps import installed_apps, launch  # noqa: E402

APP_ID = "dev.spark.Launcher"

CSS = """
window.spark-launcher { background: alpha(black, 0.35); }
.launcher-box {
  background: @window_bg_color;
  border-radius: 14px;
  padding: 12px;
  box-shadow: 0 8px 32px alpha(black, 0.45);
}
.launcher-box list { background: transparent; }
.launcher-box row { padding: 6px 8px; border-radius: 8px; }
.launcher-crumb { font-weight: bold; }
.launcher-confirm { padding: 16px 8px; font-size: 1.1em; }
.launcher-volume-pct { min-width: 4em; }
"""


def _icon(name: str) -> Gtk.Image:
    image = Gtk.Image(pixel_size=24)
    if name:
        try:
            image.set_from_gicon(Gio.Icon.new_for_string(name))
            return image
        except GLib.Error:
            pass
    image.set_from_icon_name("application-x-executable")
    return image


def _dock_state() -> Optional[bool]:
    shell = Gio.Settings.new("org.gnome.shell")
    installed = any(os.path.isdir(os.path.join(d, DOCK_UUID)) for d in DOCK_DIRS)
    return dock_state(installed, list(shell.get_strv("enabled-extensions")), list(shell.get_strv("disabled-extensions")))


class LauncherWindow(Gtk.ApplicationWindow):
    def __init__(self, app: "LauncherApp"):
        super().__init__(application=app, decorated=False, title="Spark Menu")
        self.add_css_class("spark-launcher")
        self.launcher_app = app
        self.cmds = find_commands()
        tiling = tiling_state(self.cmds, tiling_active, os.path.isdir(os.path.dirname(FORGE_SCHEMADIR)))
        self.volume = read_volume()
        self.nav = Nav(build_tree(installed_apps(), tiling, self.cmds, _dock_state(),
                                  read_speaker(self.cmds.bluetooth), self.volume))
        self.volume_muted = self.volume.muted if self.volume else False
        self.volume_timer = 0
        self.volume_target: Optional[int] = None
        self.pending: Optional[Item] = None
        self.opened_at = time.monotonic()
        self.gate = EnterGate()

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, width_request=560,
                           halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, css_classes=["launcher-box"])
        self.crumb = Gtk.Label(xalign=0, visible=False, css_classes=["launcher-crumb", "dim-label"])
        self.search = Gtk.SearchEntry(placeholder_text="Search apps and actions", hexpand=True)
        self.search.connect("search-changed", lambda *_: self._render())
        self.search.set_key_capture_widget(self)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=True)
        self.list.connect("row-activated", lambda _l, row: self._activate(row.item))
        scroller = Gtk.ScrolledWindow(child=self.list, propagate_natural_height=True, max_content_height=440,
                                      hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.confirm = Gtk.Label(wrap=True, xalign=0, visible=False, css_classes=["launcher-confirm"])
        for widget in (self.crumb, self.search, scroller, self.confirm):
            self.box.append(widget)
        self.scroller = scroller
        self.set_child(self.box)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        keys.connect("key-released", self._on_key_released)
        self.add_controller(keys)

        click = Gtk.GestureClick()
        click.connect("pressed", self._on_click)
        self.add_controller(click)

        self.connect("notify::is-active", self._on_active_changed)
        self._render()
        self.fullscreen()
        self._focus_search()

    # -- display -------------------------------------------------------------
    def _volume_row(self, item: Item) -> Gtk.ListBoxRow:
        line = Gtk.Box(spacing=12)
        line.append(_icon(item.icon))
        line.append(Gtk.Label(label=item.label, xalign=0))
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, STEP)
        scale.set_hexpand(True)
        scale.set_draw_value(False)
        scale.set_focusable(False)  # Left / Right are handled by the window, typing stays in search
        scale.set_value(self.volume.percent if self.volume else 0)
        pct = Gtk.Label(xalign=1, css_classes=["dim-label", "launcher-volume-pct"])
        line.append(scale)
        line.append(pct)
        row = Gtk.ListBoxRow(child=line)
        row.item, row.scale, row.pct = item, scale, pct
        self._show_volume(row)
        scale.connect("value-changed", lambda *_: self._on_volume(row))
        return row

    def _show_volume(self, row) -> None:
        value = int(round(row.scale.get_value()))
        row.pct.set_label("MUTED" if self.volume_muted else f"{value}%")

    def _on_volume(self, row) -> None:
        self.volume_target = clamp(round(row.scale.get_value()))
        if self.volume_muted:
            self.volume_muted = False
            self._spawn(mute_command(False))
        self._show_volume(row)
        if not self.volume_timer:  # at most ~20 wpctl calls a second while dragging
            self.volume_timer = GLib.timeout_add(50, self._apply_volume)

    def _apply_volume(self) -> bool:
        self.volume_timer = 0
        if self.volume_target is not None:
            self._spawn(set_volume_command(self.volume_target))
            self.volume_target = None
        return GLib.SOURCE_REMOVE

    @staticmethod
    def _spawn(argv: tuple) -> None:
        try:
            subprocess.Popen(list(argv), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as exc:
            notify_send(f"{argv[0]} failed: {exc.strerror or exc}")

    def _row(self, item: Item, searching: bool) -> Gtk.ListBoxRow:
        if item.kind == "volume":
            return self._volume_row(item)
        line = Gtk.Box(spacing=12)
        line.append(_icon(item.icon))
        line.append(Gtk.Label(label=item.label, xalign=0, hexpand=True))
        right = item.location if searching and item.location else item.tag
        if right:
            line.append(Gtk.Label(label=right, css_classes=["dim-label"]))
        if item.kind == "group":
            line.append(Gtk.Image(icon_name="go-next-symbolic"))
        row = Gtk.ListBoxRow(child=line)
        row.item = item
        return row

    def _render(self) -> None:
        query = self.search.get_text()
        self.list.remove_all()
        for item in self.nav.visible(query):
            self.list.append(self._row(item, bool(query.strip())))
        first = self.list.get_row_at_index(0)
        if first is not None:
            self.list.select_row(first)
        title = self.nav.title()
        self.crumb.set_label(title)
        self.crumb.set_visible(bool(title) and not query.strip())

    def _focus_search(self) -> None:
        self.search.grab_focus()
        self.search.set_position(-1)  # caret at end, nothing selected (typing must not replace the text)

    def _move(self, step: int) -> None:
        row = self.list.get_selected_row()
        index = (row.get_index() if row else -1) + step
        target = self.list.get_row_at_index(max(index, 0))
        if target is not None:
            self.list.select_row(target)
            target.grab_focus()
            self._focus_search()

    # -- input ---------------------------------------------------------------
    def _on_key_released(self, _ctrl, keyval, _code, _state) -> None:
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.gate.release()

    def _on_key(self, _ctrl, keyval, _code, state) -> bool:
        is_enter = keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter)
        if self.pending is not None:
            if is_enter:
                if self.gate.press(CONFIRM_DELAY):
                    item, self.pending = self.pending, None
                    self._run(item)
            elif keyval == Gdk.KEY_Escape:
                self._cancel_confirm()
            return True
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Right):
            row = self.list.get_selected_row()
            if row is not None and getattr(row, "scale", None) is not None:
                step = STEP if keyval == Gdk.KEY_Right else -STEP
                row.scale.set_value(clamp(row.scale.get_value() + step))
                return True
            return False
        if keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
            self._move(1 if keyval == Gdk.KEY_Down else -1)
            return True
        if is_enter:
            if not self.gate.press():
                return True  # held / repeating since the last level change
            row = self.list.get_selected_row()
            if row is not None:
                self._activate(row.item)
            return True
        if keyval == Gdk.KEY_BackSpace and not self.search.get_text() and self.nav.back():
            self._render()
            return True
        return False

    def _on_click(self, _gesture, _n, x, y) -> None:
        ok, bounds = self.box.compute_bounds(self)
        point = Graphene.Point()
        point.init(x, y)
        if ok and not bounds.contains_point(point):
            self.close()

    def _on_active_changed(self, *_args) -> None:
        # Losing focus closes the launcher (ignore the first moment while it maps).
        if not self.is_active() and time.monotonic() - self.opened_at > 0.5 and self.get_visible():
            self.close()

    # -- actions -------------------------------------------------------------
    def _activate(self, item: Item) -> None:
        if item.kind == "volume":
            return  # the slider row: Left / Right or drag; Enter does nothing
        if item.kind == "group":
            self.nav.enter(item)
            self.search.set_text("")
            self._render()
            self._focus_search()
            self.gate.shown()
            return
        if item.confirm:
            self.gate.shown()
            self.pending = item
            self.confirm.set_label(item.confirm)
            self.confirm.set_visible(True)
            self.scroller.set_visible(False)
            self.search.set_sensitive(False)
            return
        self._run(item)

    def _cancel_confirm(self) -> None:
        self.pending = None
        self.confirm.set_visible(False)
        self.scroller.set_visible(True)
        self.search.set_sensitive(True)
        self._focus_search()

    def _run(self, item: Item) -> None:
        app = self.launcher_app
        self.do_close_request()  # send a volume change that is still waiting
        self.set_visible(False)
        if item.app_id:
            error = launch(item.app_id, self.get_display().get_app_launch_context())
            if error:
                notify_send(error)
            self.destroy()
            return
        app.hold()

        def work():
            try:
                run_command(item.command, item.wait)
            finally:
                GLib.idle_add(app.release)

        threading.Thread(target=work, daemon=False).start()
        self.destroy()


    def do_close_request(self) -> bool:
        if self.volume_timer:
            GLib.source_remove(self.volume_timer)
            self._apply_volume()
        return False


class LauncherApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_startup(self):
        Adw.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        window = self.props.active_window or next(iter(self.get_windows()), None)
        if window is not None and window.get_visible():
            window.close()  # second SUPER+SPACE closes the launcher
            return
        LauncherWindow(self).present()


def run_launcher() -> int:
    GLib.set_prgname(APP_ID)
    return LauncherApp().run([])
