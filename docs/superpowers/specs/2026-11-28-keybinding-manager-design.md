# Spark Menu — v2: keybinding manager

Date: 2026-11-28 · Box: DGX Spark (aarch64, Ubuntu 24.04, GNOME 46 on **X11**)
Builds on v1 (`2026-11-28-keybinding-cheatsheet-design.md`).

## Goal

Make the `SUPER+K` window editable: rebind, clear and reset GNOME shortcuts,
add/edit/delete custom shortcuts, and detect clashes, without ever fighting
`omarchy-tiling`.

## Non-goals (v2)

- Editing the Omarchy tiling keys (Forge) or anything `omarchy-tiling` sets.
  `omarchy-tiling` is not changed; spark-menu only *reads* its state files.
- Undo history / change log.
- Dock app hotkeys (`app-hotkey-N`), app-internal shortcuts, the launcher (stage C).
- A command-line editing interface.

## Decisions

| Decision | Choice |
|---|---|
| Scope | Rebind existing shortcuts (change, add combo, remove combo, clear, reset to default) + add/edit/delete custom shortcuts |
| Where | Inside the existing `SUPER+K` window (click a row → dialog) |
| Tiling ON | Keys `omarchy-tiling` has borrowed are locked (🔒) until tiling is off |
| Clash with a live shortcut | Ask: "Take it over?" — Take over / Cancel |
| Clash with a Forge tiling key | Save, warn, ⚠ badge on both rows |

## Lock rules

`lock_reason(entry, tiling_on, borrowed)` returns `None` (editable) or the reason text.

| Row | Tiling OFF | Tiling ON |
|---|---|---|
| `forge` source | "Tiling key — managed by omarchy-tiling" | same |
| `dock` source | "Set by Ubuntu Dock" | same |
| custom path `…/custom-keybindings/omarchy-terminal/` | "Set by tiling" | same |
| GNOME key whose `(schema, key)` is in `borrowed` | editable | "Set by tiling — turn tiling off to edit" |
| other GNOME keys (`wm`, `shell`, `mutter`, `media`) | editable | editable |
| other custom shortcuts | edit + delete | edit only (binding/name/command) |
| **Add shortcut** button | enabled | disabled, tooltip "Turn tiling off to add shortcuts" |

Why custom add/delete lock while ON: the snapshot contains `media-keys
custom-keybindings` (the path list), so `off` would undo a list change. A
custom shortcut's own `binding`/`name`/`command` live at its path and are not
in the snapshot, so editing them is safe.

`borrowed` = the `(schema, key)` pairs in
`~/.local/state/omarchy-tiling/gnome-settings.snapshot` (tab-separated
`schema<TAB>key<TAB>value`; ignore lines whose schema is not a gsettings schema
id, e.g. the tiling-assistant line). If tiling is ON and the file is missing or
unreadable, every GNOME key (`wm`, `shell`, `mutter`, `media`) is treated as
borrowed (safe default).

The tiling state and `borrowed` are re-read when the window reloads and again
at save time.

## Behaviour

### Rows

- Editable rows are activatable (click/Enter opens the edit dialog).
- Locked rows show a lock icon; the reason is the row's subtitle (Forge rows
  keep "tiling off" when tiling is off, joined with the reason).
- Rows in a clash show a ⚠ icon; tooltip lists the other shortcut(s).
- Header gains: **Add** button, **Clashes** toggle (show only clashing rows),
  **Show unassigned** toggle (include shortcuts with no keys; off by default).
- Search still filters; toggles combine with search.

### Edit dialog (`Adw.Dialog`)

- Title = shortcut description. Shows current combos as keycaps, each with a
  remove button.
- **Set shortcut**: enters capture mode ("Press keys…"). While capturing,
  system shortcuts are inhibited (`Gdk.Toplevel.inhibit_system_shortcuts`);
  Escape cancels capture; Backspace alone clears. A modifier-only press is
  ignored until a non-modifier key arrives. Captured combo replaces the
  combo list (all existing combos).
- **Add another combo**: same capture, appends. Hidden for custom shortcuts
  (GNOME stores one `binding` string).
- **Type it** entry: accepts text like `super+shift+left`, `ctrl+alt+t`,
  `super+.`; parsed by `accel.parse_typed`; invalid → inline error, Save disabled.
- **Clear**: empty combo list.
- **Reset to default** (GNOME keys only): `gsettings reset`.
- Custom shortcuts also: **Name** and **Command** fields, **Delete** button
  (Delete disabled while tiling is ON).
- **Save** writes; **Cancel**/Escape discards. Nothing is written before Save
  (except Reset and Delete, which act immediately after an `Adw.AlertDialog`
  confirmation).

### Add dialog

Name (required), Command (required), one combo (capture or typed, required).
Saves as a new custom shortcut.

### Clash checks

Run when a combo is captured/typed, against all entries except the one being edited:

1. Same normalised accel as a **forge** entry → warning shown in the dialog
   ("SUPER+J is a tiling key — they will fight while tiling is ON"); Save allowed.
2. Same accel as a **locked** non-forge entry → error "Used by *X* (locked)";
   Save disabled.
3. Same accel as an **editable** entry → on Save, `Adw.AlertDialog`
   "SUPER+E is used by *Open Files*. Take it over?" — **Take over** removes
   that accel from the other entry, then saves; **Cancel** returns to the dialog.

`find_conflicts(entries)` marks every pair of entries sharing a normalised
accel (including forge vs GNOME while tiling is on) for the ⚠ badges.

## Architecture

```
spark_menu/keymap/
  sources.py    Raw gains `schema` (full schema id; custom = "…custom-keybinding:<path>")
  accel.py      normalize(accel) -> str ; parse_typed(text) -> str | None
  locks.py      read_borrowed(path) -> set[(schema, key)] | None ;
                lock_reason(entry, tiling_on, borrowed) -> str | None
  conflicts.py  find_conflicts(entries) -> dict[id, list[Entry]] ;
                check(entries, entry, accel) -> Clash(kind, other)
  writer.py     Writer(run): set_accels, reset, add_custom, update_custom,
                delete_custom, take_over ; raises WriteError
  model.py      Entry gains schema, lock (str|None), clashes; build keeps
                unassigned entries (flag `unassigned`); load() also returns borrowed
spark_menu/app/
  window.py     rows/badges/toggles/Add; opens dialogs; reloads after writes; toasts
  editor.py     EditDialog, AddDialog, take-over/confirm alerts, key capture
```

`keymap/` still imports no GTK. Entry identity for conflicts/dialogs = `(schema, key)`.

### accel.normalize

Lower-cases the key name, maps `<Primary>`→`<Control>`, deduplicates and
orders modifiers as Super, Control, Alt, Shift; returns e.g.
`<Super><Shift>left`. Used only for comparison; writes keep GTK form.

### accel.parse_typed

Splits on `+` (a trailing `+` means the plus key, `super++`); modifier words
`super|win|meta`, `ctrl|control|primary`, `alt`, `shift` (case-insensitive);
symbols `-`→`minus`, `=`→`equal`, `.`→`period`, `,`→`comma`, `/`→`slash`;
arrow words `left/right/up/down`; `enter`→`Return`, `esc`→`Escape`; single
letters/digits; F1–F12; other names must be valid GTK key names (check via a
supplied validator, `Gtk.accelerator_parse` in the app, permissive in tests).
Needs exactly one non-modifier key. Returns GTK accel (`<Shift><Super>Left`) or `None`.

### writer

All via the injectable runner (`gsettings_runner`; returns `None` on failure).
Every `set` is followed by a `get` that must parse to the written value, else
`WriteError`.

| Operation | gsettings |
|---|---|
| `set_accels(entry, accels)` GNOME | `set <schema> <key> "['a', 'b']"` (empty → `"@as []"`) |
| `set_accels` custom | `set <schema:path> binding '<a>'` (empty → `''`) |
| `reset(entry)` | `reset <schema> <key>` |
| `add_custom(name, command, accel)` | pick lowest unused `customN` (N from 0) not in the list; set `name`, `command`, `binding` at the path; then `set media-keys custom-keybindings` with the path appended |
| `update_custom(entry, name, command, accel)` | set the three keys at the path |
| `delete_custom(entry)` | set the list without the path, then `reset-recursively <schema:path>` |
| `take_over(owner, accel, target, new_accels)` | `set_accels(owner, owner minus accel)`, then write target; if the target write fails, `set_accels(owner, original)` and raise |

Before any write, the window re-runs `load()` and checks `lock_reason` (and for
add/delete, that tiling is OFF); if locked now, refuse with the reason.

## Error handling

| Situation | Behaviour |
|---|---|
| Write fails / read-back mismatch | error toast with the key name; take-over rolled back |
| Row became locked since dialog opened | save refused, toast with reason, window reloads |
| Typed combo unparsable | inline error, Save disabled |
| Snapshot missing while tiling ON | all GNOME keys treated as borrowed |
| System-shortcut inhibit not granted | capture still runs; hint "If a key does something else, type it below" |

## Testing

- **pytest** (fake runner records commands; no real settings touched):
  `normalize` equivalences; `parse_typed` good/bad inputs; `read_borrowed`
  (good file, tiling-assistant line, missing file); `lock_reason` for every row
  in the lock table, both states; `check` for forge/locked/editable/none;
  `find_conflicts`; writer command sequences for each operation, read-back
  mismatch → `WriteError`, `customN` numbering with gaps, take-over rollback;
  `build_entries` keeps unassigned entries flagged.
- **By hand at the desktop**: rebind "Show the notification list" and set it
  back; type-it entry; take-over prompt; add then delete a custom shortcut;
  with tiling ON, borrowed rows and Add are locked, custom binding edit works,
  and after `omarchy-tiling off` the edit survived.
