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
