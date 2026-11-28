"""Spark Menu window: every live shortcut, searchable and editable."""

from __future__ import annotations

from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from ..keymap.conflicts import SaveCheck, check_all  # noqa: E402
from ..keymap.locks import ADD_DELETE_LOCK  # noqa: E402
from ..keymap.model import Entry, accel_to_display, filter_entries, group_entries, load, restore_pending  # noqa: E402
from ..keymap.writer import WriteError, Writer  # noqa: E402
from .editor import AddDialog, EditDialog  # noqa: E402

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
.clash { color: @warning_color; }
"""


def _keys_box(entry: Entry) -> Gtk.Box:
    # One combo per line, right-aligned, so rows with several combos grow
    # taller instead of wider (a wide suffix squeezes the title to one letter per line).
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                  valign=Gtk.Align.CENTER, halign=Gtk.Align.END)
    if entry.unassigned:
        box.append(Gtk.Label(label="Unassigned", css_classes=["dim-label"], halign=Gtk.Align.END))
        return box
    for i, combo in enumerate(entry.display):
        line = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        if i:
            line.append(Gtk.Label(label="or", css_classes=["dim-label"]))
        for j, part in enumerate(combo.split(" + ")):
            if j:
                line.append(Gtk.Label(label="+", css_classes=["dim-label"]))
            line.append(Gtk.Label(label=part, css_classes=["keycap"]))
        box.append(line)
    return box


def _q(text: str) -> str:
    return f"“{text}”"


class KeysWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Spark Menu — Keybindings",
                         default_width=900, default_height=700)
        self.entries: list[Entry] = []
        self.notes: list[str] = []
        self.tiling_on = False
        self.restore_pending = False
        self.writer = Writer()
        self._groups: list[Adw.PreferencesGroup] = []

        self.search = Gtk.SearchEntry(
            placeholder_text="Search shortcuts — e.g. swap, super shift, workspace", hexpand=True)
        self.search.connect("search-changed", lambda *_: self._render())

        self.status = Gtk.Label()
        self.add_btn = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Add shortcut")
        self.add_btn.connect("clicked", lambda *_: self._open_add())
        self.clash_toggle = Gtk.ToggleButton(label="Clashes", tooltip_text="Show only shortcuts that clash")
        self.unassigned_toggle = Gtk.ToggleButton(label="Unassigned",
                                                  tooltip_text="Also show shortcuts with no keys")
        for toggle in (self.clash_toggle, self.unassigned_toggle):
            toggle.connect("toggled", lambda *_: self._render())

        header = Adw.HeaderBar()
        header.set_title_widget(self.search)
        header.pack_start(self.add_btn)
        header.pack_end(self.status)
        header.pack_end(self.unassigned_toggle)
        header.pack_end(self.clash_toggle)

        self.page = Adw.PreferencesPage(vexpand=True)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body.append(self.page)
        self.notes_label = Gtk.Label(xalign=0, wrap=True, visible=False,
                                     css_classes=["dim-label", "caption", "notes"])
        body.append(self.notes_label)
        self.toasts = Adw.ToastOverlay(child=body)

        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.set_content(self.toasts)
        self.set_content(view)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

        self.reload()
        self.search.grab_focus()

    # -- loading and showing ----------------------------------------------
    def reload(self) -> None:
        self.entries, self.notes, self.tiling_on = load()
        self.restore_pending = restore_pending()  # omarchy-tiling `off` will restore its snapshot
        self.status.set_label(f"Tiling: {'ON' if self.tiling_on else 'OFF'}")
        if self.tiling_on:
            self.status.remove_css_class("dim-label")
        else:
            self.status.add_css_class("dim-label")
        self.add_btn.set_sensitive(not self.restore_pending)
        self.add_btn.set_tooltip_text(ADD_DELETE_LOCK if self.restore_pending else "Add shortcut")
        self.notes_label.set_label("\n".join(self.notes))
        self.notes_label.set_visible(bool(self.notes))
        self._render()

    def _on_key(self, _ctrl, keyval, keycode, state) -> bool:
        dialog = self.get_visible_dialog()
        if dialog is not None:
            handler = getattr(dialog, "handle_capture_key", None)
            return bool(handler and handler(keyval, keycode, state))
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _render(self) -> None:
        for group in self._groups:
            self.page.remove(group)
        self._groups = []
        shown = filter_entries(self.entries, self.search.get_text())
        if not self.unassigned_toggle.get_active():
            shown = [e for e in shown if not e.unassigned]
        if self.clash_toggle.get_active():
            shown = [e for e in shown if e.clashes]
        for name, items in group_entries(shown):
            group = Adw.PreferencesGroup(title=name)
            for entry in items:
                group.add(self._row(entry))
            self.page.add(group)
            self._groups.append(group)
        if not self._groups:
            empty = Adw.PreferencesGroup(title="No shortcuts match")
            self.page.add(empty)
            self._groups.append(empty)

    def _row(self, entry: Entry) -> Adw.ActionRow:
        row = Adw.ActionRow(title=GLib.markup_escape_text(entry.description))
        subtitle = []
        if not entry.active:
            subtitle.append("tiling off")
            row.add_css_class("inactive")
        if entry.lock:
            subtitle.append(entry.lock)
            row.add_prefix(Gtk.Image(icon_name="changes-prevent-symbolic", tooltip_text=entry.lock))
        if subtitle:
            row.set_subtitle(GLib.markup_escape_text(" · ".join(subtitle)))
        if entry.clashes:
            row.add_prefix(Gtk.Image(icon_name="dialog-warning-symbolic", css_classes=["clash"],
                                     tooltip_text="Clashes with: " + ", ".join(entry.clashes)))
        row.add_suffix(_keys_box(entry))
        if entry.editable:
            row.set_activatable(True)
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", lambda _r, e=entry: self._open_edit(e))
        return row

    # -- dialogs ------------------------------------------------------------
    def _toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    def _open_edit(self, entry: Entry) -> None:
        EditDialog(entry, self.entries, self.restore_pending, self._save_edit, self._reset, self._delete).present(self)

    def _open_add(self) -> None:
        if self.restore_pending:
            self._toast(ADD_DELETE_LOCK)
            return
        AddDialog(self.entries, self._save_add).present(self)

    def _error(self, heading: str, body: str) -> None:
        """Failure notice that stays visible above an open dialog (toasts sit underneath it)."""
        alert = Adw.AlertDialog(heading=heading, body=body)
        alert.add_response("ok", "OK")
        alert.set_close_response("ok")
        alert.present(self)

    def _fresh(self, entry: Entry) -> tuple[Optional[Entry], Optional[str]]:
        """Reload, then return the shortcut as it is now and why it can't be changed (None if it can)."""
        self.reload()
        current = next((e for e in self.entries if e.ident == entry.ident), None)
        if current is None:
            return None, "Couldn't find that shortcut in the current settings"
        return current, current.lock

    def _blocked_text(self, check: SaveCheck) -> str:
        c = check.blocked[0]
        return f"{accel_to_display(c.accel)} is used by {_q(c.other.description)} (locked)"

    # -- saving -------------------------------------------------------------
    # A "build" reloads and re-validates, then returns (refusal, check, apply): a refusal
    # reason (shortcut gone/locked), or the fresh SaveCheck and the write to run.
    def _save_edit(self, dialog, entry: Entry, accels: list[str], name, command) -> None:
        def build():
            current, reason = self._fresh(entry)
            if reason:
                return reason, None, None
            check = check_all(self.entries, current, accels)
            if current.source == "custom":
                def apply():
                    self.writer.update_custom(current, name, command, accels[0] if accels else "")
            else:
                def apply():
                    self.writer.set_accels(current, accels)
            return None, check, apply
        self._write(dialog, build, f"Saved {_q(name or entry.description)}")

    def _save_add(self, dialog, name: str, command: str, accel: str) -> None:
        def build():
            self.reload()
            if self.restore_pending:
                return ADD_DELETE_LOCK, None, None
            return None, check_all(self.entries, None, [accel]), lambda: self.writer.add_custom(name, command, accel)
        self._write(dialog, build, f"Added {_q(name)}")

    def _write(self, dialog, build: Callable[[], tuple], done: str) -> None:
        reason, check, apply = build()
        if reason:
            self._toast(reason)
            dialog.force_close()
            return
        if check.blocked:
            self._error("Not saved", self._blocked_text(check))
            return
        shown = {c.other.ident for c in check.takeovers}
        if check.warnings:
            done += " — clashes with a tiling key"

        def run():
            nonlocal check, apply
            if check.takeovers:  # the answer may be late: validate against what is on disk now
                reason, check, apply = build()
                if reason or check.blocked or {c.other.ident for c in check.takeovers} != shown:
                    self._error("Not saved", reason or "The shortcuts changed while you were deciding. "
                                "Nothing was written; please try again.")
                    return
            try:
                if check.takeovers:
                    self.writer.take_over(list(check.takeovers), apply)
                else:
                    apply()
            except Exception as exc:  # noqa: BLE001 - nothing may escape a signal handler silently
                self.reload()
                self._error("Not saved", str(exc))
                return
            dialog.force_close()
            self.reload()
            self._toast(done)

        if not check.takeovers:
            run()
            return
        body = "\n".join(f"{accel_to_display(c.accel)} is used by {_q(c.other.description)}."
                         for c in check.takeovers)
        alert = Adw.AlertDialog(heading="Take over the shortcut?",
                                body=body + "\nTaking it over removes it from there.")
        alert.add_response("cancel", "Cancel")
        alert.add_response("take", "Take over")
        alert.set_response_appearance("take", Adw.ResponseAppearance.SUGGESTED)
        alert.set_default_response("take")
        alert.set_close_response("cancel")
        alert.connect("response", lambda _a, response: run() if response == "take" else None)
        alert.present(self)

    def _reset(self, dialog, entry: Entry) -> None:
        dialog.editor.stop_capture()
        self._confirm(f"Reset {_q(entry.description)}?", "It goes back to GNOME's default keys.", "Reset",
                      lambda: self._act(dialog, entry, False, "reset", f"Reset {_q(entry.description)}"))

    def _delete(self, dialog, entry: Entry) -> None:
        dialog.editor.stop_capture()
        self._confirm(f"Delete {_q(entry.description)}?", "This custom shortcut will be removed.", "Delete",
                      lambda: self._act(dialog, entry, True, "delete_custom", f"Deleted {_q(entry.description)}"))

    def _act(self, dialog, entry: Entry, deleting: bool, method: str, done: str) -> None:
        def build():
            current, reason = self._fresh(entry)
            if reason is None and deleting and self.restore_pending:
                reason = ADD_DELETE_LOCK
            if reason:
                return reason, None, None
            return None, SaveCheck((), (), ()), lambda: getattr(self.writer, method)(current)
        self._write(dialog, build, done)

    def _confirm(self, heading: str, body: str, label: str, then: Callable[[], None]) -> None:
        alert = Adw.AlertDialog(heading=heading, body=body)
        alert.add_response("cancel", "Cancel")
        alert.add_response("ok", label)
        alert.set_response_appearance("ok", Adw.ResponseAppearance.DESTRUCTIVE)
        alert.set_close_response("cancel")
        alert.connect("response", lambda _a, response: then() if response == "ok" else None)
        alert.present(self)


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
        window = self.props.active_window
        if window:
            window.reload()
        else:
            window = KeysWindow(self)
        window.present()


def run_app() -> int:
    # argv is not forwarded so `keys` isn't parsed as a GApplication argument.
    return SparkMenuApp().run([])
