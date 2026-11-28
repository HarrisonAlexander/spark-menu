"""Dialogs for changing shortcuts: edit, add, and the combo editor they share."""

from __future__ import annotations

from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from ..keymap.accel import is_bindable, normalize, parse_typed  # noqa: E402
from ..keymap.conflicts import SaveCheck, check_all  # noqa: E402
from ..keymap.locks import ADD_DELETE_LOCK  # noqa: E402
from ..keymap.model import Entry, accel_to_display  # noqa: E402

_MODIFIER_KEYVALS = {
    Gdk.KEY_Shift_L, Gdk.KEY_Shift_R, Gdk.KEY_Control_L, Gdk.KEY_Control_R,
    Gdk.KEY_Alt_L, Gdk.KEY_Alt_R, Gdk.KEY_Super_L, Gdk.KEY_Super_R,
    Gdk.KEY_Meta_L, Gdk.KEY_Meta_R, Gdk.KEY_Hyper_L, Gdk.KEY_Hyper_R,
    Gdk.KEY_ISO_Level3_Shift, Gdk.KEY_Caps_Lock, Gdk.KEY_Num_Lock,
}
_MOD_MASK = (Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.CONTROL_MASK
             | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK)


def gtk_key_valid(name: str) -> bool:
    ok, key, _mods = Gtk.accelerator_parse(name)
    return bool(ok) and key != 0


def accel_from_key(display: Gdk.Display, keyval: int, keycode: int, state: Gdk.ModifierType) -> Optional[str]:
    """GTK accelerator for a key press; None for a bare modifier. Shift+1 stays `<Shift>1`, not `!`."""
    if keyval in _MODIFIER_KEYVALS:
        return None
    ok, base, *_ = display.translate_key(keycode, Gdk.ModifierType(0), 0)
    if ok and base:
        keyval = base
    keyval = Gdk.keyval_to_lower(keyval)
    return Gtk.accelerator_name(keyval, Gdk.ModifierType(state & _MOD_MASK))


class ComboEditor(Gtk.Box):
    """The combos being edited: capture, type, remove, clear; shows clashes."""

    def __init__(self, entries: list[Entry], entry: Optional[Entry], accels, single: bool,
                 on_change: Callable[[], None]):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.entries, self.entry, self.single, self.on_change = entries, entry, single, on_change
        self.accels: list[str] = list(accels)
        self.mode: Optional[str] = None  # "set" | "add" while capturing
        self.check = SaveCheck((), (), ())
        self._rows: list[Gtk.Widget] = []
        self._inhibited: Optional[Gdk.Toplevel] = None
        self._typed_mode = "set"  # how typed text applies if capture ended by focusing the type-it row

        self.list_group = Adw.PreferencesGroup(title="Keys")
        self.append(self.list_group)

        buttons = Gtk.Box(spacing=6)
        self.set_btn = Gtk.Button(label="Set shortcut")
        self.set_btn.connect("clicked", lambda *_: self.start_capture("set"))
        self.add_btn = Gtk.Button(label="Add another combo", visible=not single)
        self.add_btn.connect("clicked", lambda *_: self.start_capture("add"))
        clear_btn = Gtk.Button(label="Clear")
        clear_btn.connect("clicked", lambda *_: self._clear())
        for button in (self.set_btn, self.add_btn, clear_btn):
            buttons.append(button)
        self.append(buttons)

        self.capture_label = Gtk.Label(xalign=0, wrap=True, visible=False, css_classes=["accent"])
        self.append(self.capture_label)

        typed_group = Adw.PreferencesGroup()
        self.typed = Adw.EntryRow(title="Or type it — e.g. super+shift+left", show_apply_button=True)
        self.typed.connect("changed", self._on_typed_changed)
        self.typed.connect("apply", lambda *_: self.commit_typed())
        focus = Gtk.EventControllerFocus()
        focus.connect("enter", lambda *_: self._on_typed_focus())
        self.typed.add_controller(focus)
        typed_group.add(self.typed)
        self.append(typed_group)

        self.clash_label = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.append(self.clash_label)

        self._refresh(notify=False)

    # -- capture ---------------------------------------------------------
    def start_capture(self, mode: str) -> None:
        self.mode = mode
        self._typed_mode = "set"
        self.capture_label.set_label("Press the keys now…  Esc cancels, Backspace clears.\n"
                                     "If a key does something else instead, type it below.")
        self.capture_label.set_visible(True)
        self.set_btn.grab_focus()
        if self._inhibited is None:
            surface = self._surface()
            if surface is not None:
                surface.inhibit_system_shortcuts(None)
                self._inhibited = surface

    def stop_capture(self) -> None:
        self.mode = None
        self.capture_label.set_visible(False)
        surface, self._inhibited = self._inhibited, None
        if surface is not None:
            surface.restore_system_shortcuts()

    def _on_typed_focus(self) -> None:
        if self.mode is not None:
            self._typed_mode = self.mode
            self.stop_capture()

    def _typed_has_focus(self) -> bool:
        root = self.get_root()
        focus = root.get_focus() if root is not None else None
        return focus is not None and (focus is self.typed or focus.is_ancestor(self.typed))

    def _clear(self) -> None:
        self.stop_capture()
        self.typed.set_text("")
        self._replace([])

    @property
    def has_pending_combo(self) -> bool:
        return self._typed_accel() is not None

    def _surface(self) -> Optional[Gdk.Toplevel]:
        root = self.get_root()
        surface = root.get_surface() if root is not None else None
        return surface if isinstance(surface, Gdk.Toplevel) else None

    def handle_key(self, keyval: int, keycode: int, state: Gdk.ModifierType) -> bool:
        if self.mode is None or self._typed_has_focus():
            return False
        bare = not (state & _MOD_MASK)
        if keyval == Gdk.KEY_Escape and bare:
            self.stop_capture()
            return True
        if keyval == Gdk.KEY_BackSpace and bare:
            self.stop_capture()
            self._replace([])
            return True
        accel = accel_from_key(self.get_display(), keyval, keycode, state)
        if accel is None:
            return True  # bare modifier: keep listening
        if not is_bindable(accel):
            self.capture_label.set_label("Add Super, Ctrl or Alt — a key on its own would stop typing it.")
            return True
        mode = self.mode
        self.stop_capture()
        self._take(accel, mode)
        return True

    # -- typed -----------------------------------------------------------
    def _typed_accel(self) -> Optional[str]:
        return parse_typed(self.typed.get_text(), gtk_key_valid)

    @property
    def typed_invalid(self) -> bool:
        return bool(self.typed.get_text().strip()) and self._typed_accel() is None

    def _on_typed_changed(self, row: Adw.EntryRow) -> None:
        if self.typed_invalid:
            row.add_css_class("error")
        else:
            row.remove_css_class("error")
        self._update_check()
        self.on_change()

    def _prospective(self) -> list[str]:
        """The combos as they would be if the typed text were applied now."""
        typed = self._typed_accel()
        if not typed:
            return list(self.accels)
        mode = self.mode or self._typed_mode
        if self.single or mode != "add":
            return [typed]
        if normalize(typed) in {normalize(a) for a in self.accels}:
            return list(self.accels)
        return self.accels + [typed]

    def commit_typed(self) -> list[str]:
        """Apply valid typed text (adds if capturing in add mode, else replaces); return the combos."""
        accel = self._typed_accel()
        if accel:
            mode = "add" if (self.mode or self._typed_mode) == "add" else "set"
            self.stop_capture()
            self.typed.set_text("")
            self._take(accel, mode)
            self._typed_mode = "set"
        return list(self.accels)

    # -- state -----------------------------------------------------------
    def _take(self, accel: str, mode: str) -> None:
        if mode == "set" or self.single:
            self._replace([accel])
        elif normalize(accel) not in {normalize(a) for a in self.accels}:
            self._replace(self.accels + [accel])

    def _replace(self, accels: list[str]) -> None:
        self.accels = list(accels)
        self._refresh()

    def _remove(self, accel: str) -> None:
        self.stop_capture()
        self._replace([a for a in self.accels if a != accel])

    def can_save(self) -> bool:
        return not self.typed_invalid and not self.check.blocked

    def _refresh(self, notify: bool = True) -> None:
        for row in self._rows:
            self.list_group.remove(row)
        self._rows = []
        for accel in self.accels:
            row = Adw.ActionRow(title=GLib.markup_escape_text(accel_to_display(accel)))
            remove = Gtk.Button(icon_name="list-remove-symbolic", valign=Gtk.Align.CENTER,
                                tooltip_text="Remove this combo", css_classes=["flat"])
            remove.connect("clicked", lambda _b, a=accel: self._remove(a))
            row.add_suffix(remove)
            self.list_group.add(row)
            self._rows.append(row)
        if not self.accels:
            row = Adw.ActionRow(title="Unassigned", css_classes=["dim-label"])
            self.list_group.add(row)
            self._rows.append(row)

        self._update_check()
        if notify:
            self.on_change()

    def _update_check(self) -> None:
        self.check = check_all(self.entries, self.entry, self._prospective())
        lines = []
        for c in self.check.blocked:
            lines.append(f"✖ {accel_to_display(c.accel)} is used by “{c.other.description}” (locked). Pick another combo.")
        for c in self.check.warnings:
            lines.append(f"⚠ {accel_to_display(c.accel)} is a tiling key (“{c.other.description}”). "
                         "They will fight while tiling is ON.")
        for c in self.check.takeovers:
            lines.append(f"ℹ {accel_to_display(c.accel)} is used by “{c.other.description}”. "
                         "Save will ask to take it over.")
        self.clash_label.set_label("\n".join(lines))
        self.clash_label.set_visible(bool(lines))
        if self.check.blocked:
            self.clash_label.add_css_class("error")
        else:
            self.clash_label.remove_css_class("error")


def _frame(dialog: Adw.Dialog, save_btn: Gtk.Button, page: Gtk.Widget) -> None:
    header = Adw.HeaderBar()
    header.pack_end(save_btn)
    scroller = Gtk.ScrolledWindow(child=page, propagate_natural_height=True,
                                  hscrollbar_policy=Gtk.PolicyType.NEVER)
    view = Adw.ToolbarView()
    view.add_top_bar(header)
    view.set_content(scroller)
    dialog.set_child(view)


def _page() -> Gtk.Box:
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                   margin_top=12, margin_bottom=18, margin_start=18, margin_end=18)


class EditDialog(Adw.Dialog):
    def __init__(self, entry: Entry, entries: list[Entry], tiling_on: bool,
                 on_save: Callable, on_reset: Callable, on_delete: Callable):
        super().__init__(title=entry.description, content_width=560)
        self.entry = entry
        self.custom = entry.source == "custom"
        self._on_save = on_save
        self.save_btn = Gtk.Button(label="Save", css_classes=["suggested-action"])
        self.save_btn.connect("clicked", lambda *_: self._save())

        page = _page()
        self.name_row = self.command_row = None
        if self.custom:
            group = Adw.PreferencesGroup(title="Shortcut")
            self.name_row = Adw.EntryRow(title="Name", text=entry.name or entry.description)
            self.command_row = Adw.EntryRow(title="Command", text=entry.command or "")
            for row in (self.name_row, self.command_row):
                row.connect("changed", lambda *_: self._update())
                group.add(row)
            page.append(group)

        self.editor = ComboEditor(entries, entry, entry.accels, single=self.custom, on_change=self._update)
        page.append(self.editor)

        actions = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        if self.custom:
            delete = Gtk.Button(label="Delete shortcut", css_classes=["destructive-action"],
                                sensitive=not tiling_on)
            if tiling_on:
                delete.set_tooltip_text(ADD_DELETE_LOCK)
            delete.connect("clicked", lambda *_: on_delete(self, entry))
            actions.append(delete)
        else:
            reset = Gtk.Button(label="Reset to default")
            reset.connect("clicked", lambda *_: on_reset(self, entry))
            actions.append(reset)
        page.append(actions)

        _frame(self, self.save_btn, page)
        self.connect("closed", lambda *_: self.editor.stop_capture())
        self._update()

    def handle_capture_key(self, keyval: int, keycode: int, state: Gdk.ModifierType) -> bool:
        return self.editor.handle_key(keyval, keycode, state)

    def _update(self) -> None:
        ok = self.editor.can_save()
        if self.custom:
            ok = ok and bool(self.name_row.get_text().strip()) and bool(self.command_row.get_text().strip())
        self.save_btn.set_sensitive(ok)

    def _save(self) -> None:
        accels = self.editor.commit_typed()
        if self.editor.check.blocked:
            return
        name = self.name_row.get_text().strip() if self.custom else None
        command = self.command_row.get_text().strip() if self.custom else None
        self._on_save(self, self.entry, accels, name, command)


class AddDialog(Adw.Dialog):
    def __init__(self, entries: list[Entry], on_save: Callable):
        super().__init__(title="Add shortcut", content_width=560)
        self._on_save = on_save
        self.save_btn = Gtk.Button(label="Save", css_classes=["suggested-action"])
        self.save_btn.connect("clicked", lambda *_: self._save())

        page = _page()
        group = Adw.PreferencesGroup(title="Shortcut")
        self.name_row = Adw.EntryRow(title="Name")
        self.command_row = Adw.EntryRow(title="Command")
        for row in (self.name_row, self.command_row):
            row.connect("changed", lambda *_: self._update())
            group.add(row)
        page.append(group)

        self.editor = ComboEditor(entries, None, [], single=True, on_change=self._update)
        page.append(self.editor)

        _frame(self, self.save_btn, page)
        self.connect("closed", lambda *_: self.editor.stop_capture())
        self._update()

    def handle_capture_key(self, keyval: int, keycode: int, state: Gdk.ModifierType) -> bool:
        return self.editor.handle_key(keyval, keycode, state)

    def _update(self) -> None:
        has_combo = bool(self.editor.accels) or self.editor.has_pending_combo
        self.save_btn.set_sensitive(
            self.editor.can_save() and has_combo
            and bool(self.name_row.get_text().strip()) and bool(self.command_row.get_text().strip()))

    def _save(self) -> None:
        accels = self.editor.commit_typed()
        if not accels or self.editor.check.blocked:
            return
        self._on_save(self, self.name_row.get_text().strip(), self.command_row.get_text().strip(), accels[0])
