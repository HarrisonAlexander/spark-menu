# Spark Menu — v1: keybinding cheat sheet

Date: 2026-11-28 · Box: DGX Spark (aarch64, Ubuntu 24.04, GNOME 46 on **X11**)

## Goal

A searchable window listing every keyboard shortcut that is live on the Spark
right now, so the user can learn the Omarchy-style tiling (`omarchy-tiling`,
Forge extension) and the rest of GNOME. Modelled on Omarchy's `SUPER+K`
keybindings view.

Spark Menu will later grow into (B) a keybinding manager (edit, rebind,
conflict detection) and (C) a `SUPER+SPACE` launcher like Omarchy's menu.
Those are **out of scope** here, but v1's structure must let them reuse the
keybinding reader without changes.

## Non-goals (v1)

- Editing or rebinding anything. v1 is read-only.
- App-internal shortcuts (Ghostty, Herdr, nvim).
- Launching apps or running a shortcut's action.
- Starting anything at login.

## Decisions

| Decision | Choice |
|---|---|
| What is listed | Every live shortcut read from the system, not a hand-kept list |
| Toolkit | Own app: Python 3 + GTK 4.14 + libadwaita 1.5 (PyGObject, already installed) |
| Project | `~/projects/spark-menu` (git). Kit pointer in `~/Butcher/DGX-SetUp/10-spark-menu/` |
| Open with | `spark-menu keys`, **`SUPER+K` (always on, tiling on or off)**, and `omarchy-tiling keys` |

## Architecture

```
bin/spark-menu            CLI entry: `keys` (window) | `keys --print` (terminal)
spark_menu/
  keymap/sources.py       which gsettings schemas/keys hold shortcuts; reads them
  keymap/catalog.py       human descriptions + group for known keys
  keymap/model.py         Entry list: accelerators -> display keys, grouping, filtering
  app/window.py           GTK4/libadwaita window (display only)
tests/                    pytest for keymap/*
```

`keymap/` has no GTK import. The window depends on `keymap/`, never the reverse.

### keymap/sources.py

Reads shortcuts with `gsettings get` (Forge with `--schemadir
~/.local/share/gnome-shell/extensions/forge@jmmaranan.com/schemas`). The read
goes through one injectable function so tests can supply fake values.

Sources:

| Source id | Schema | Notes |
|---|---|---|
| `wm` | `org.gnome.desktop.wm.keybindings` | all keys |
| `shell` | `org.gnome.shell.keybindings` | all keys |
| `mutter` | `org.gnome.mutter.keybindings`, `org.gnome.mutter.wayland.keybindings` | wayland one only if present |
| `media` | `org.gnome.settings-daemon.plugins.media-keys` | array-valued keys only |
| `custom` | `media-keys custom-keybindings` list → each relocatable `custom-keybinding:<path>` | name, command, binding |
| `forge` | `org.gnome.shell.extensions.forge.keybindings` | skip `mod-mask-mouse-tile` (not a shortcut) |
| `dock` | `org.gnome.shell.extensions.dash-to-dock` | `app-hotkey-1..10` only when `hot-keys` is true |

Every value is normalised to a list of accelerator strings (`'<Super>w'`,
`@as []` → empty list).

### keymap/catalog.py

A dict `(source, key) -> (description, group)` for the keys the user actually
meets: everything `omarchy-tiling` sets, plus common GNOME ones (switcher,
overview, screenshots, lock, volume). Groups, in display order: **Tiling,
Windows, Workspaces, Apps, System, Custom, Other**. Unknown keys fall into
*Other* with a description derived from the key name (`move-to-workspace-3` →
"Move to workspace 3"). Custom shortcuts use their own `name` and go to *Custom*.

### keymap/model.py

`Entry(description, group, accels: list[str], display: list[str], source, key, active: bool)`

- Accelerator → display: `<Shift><Super>Left` → `SUPER + SHIFT + ←`. Modifier
  order SUPER, CTRL, ALT, SHIFT. Names: `Return`→`RETURN`, `Page_Up`→`PAGE UP`,
  `minus`→`-`, `equal`→`=`, `period`→`.`, arrows → `← → ↑ ↓`, `<Primary>`/`<Control>` → `CTRL`.
- Entries with no accelerators are dropped.
- `active` is false for Forge entries when tiling is off (state file
  `~/.local/state/omarchy-tiling/active` absent or the Forge extension not
  enabled).
- `filter(entries, query)`: case-insensitive; every whitespace-separated term
  must match the description or the display keys (`swap`, `super shift`, `←`).
- `load()` returns `(entries, notes)`. A missing schema becomes a note
  ("Forge not installed — tiling shortcuts not shown"), not an error.

### app/window.py

- `Adw.Application`, id `dev.spark.Menu`. A second launch presents the existing
  window (GApplication single-instance).
- About 900×700, centred, follows the system light/dark preference.
- Header: search entry (focused on open) and a status label "Tiling: ON/OFF".
- Body: one `Adw.PreferencesGroup` per non-empty group in the order above. Rows
  show the description and the key combos as key-cap labels. Inactive Forge rows
  are dimmed with the suffix "tiling off".
- Live filtering on each keystroke; empty groups hide.
- Escape closes the window.
- Notes from `load()` appear in a small footer.

### bin/spark-menu

- `spark-menu keys`: opens the window.
- `spark-menu keys --print`: prints the same grouped list to stdout (no GTK).
- Installed to `~/.local/bin/spark-menu` by `install.sh` (repo root).

## Integration

- `install.sh`: copies the launcher into `~/.local/bin`, which points at the
  repo checkout. It also registers a GNOME custom keybinding `SUPER+K` →
  `spark-menu keys`. Idempotent: it appends its path to `custom-keybindings`
  only if missing. Nothing goes to autostart.
- `SUPER+K` must stay free in `omarchy-tiling` (it is today).
- `omarchy-tiling keys` runs `spark-menu keys` when the command exists, and
  otherwise prints its built-in cheat sheet.
- `~/Butcher/DGX-SetUp/10-spark-menu/README-DGX.md`: what it is, where the repo
  is, how to install, how to verify. Add a row to the kit's top-level README.

## Error handling

| Situation | Behaviour |
|---|---|
| Schema missing (Forge not installed, dock absent) | source skipped, footer note |
| One key fails to read | skipped, warning to stderr, rest loads |
| Tiling off | Forge rows shown dimmed, "tiling off" |
| GTK unavailable / no display | `keys` prints an error that suggests `--print`; exit code 1 |

## Testing

- **pytest** on `keymap/` with a fake reader: accelerator conversion (each
  modifier, arrows, minus/equal, `<Primary>`), multi-combo entries, empty lists
  dropped, unknown keys → Other with a derived description, custom bindings,
  Forge `active` flag, dock hotkeys only when `hot-keys` is true, missing-schema
  notes, `filter` across description and keys.
- **Live:** `spark-menu keys --print` with tiling off, then on. The Forge rows
  and changed GNOME keys must match `omarchy-tiling keys`.
- **Window:** launch, screenshot, type a query, check filtering, Escape closes,
  second launch presents the same window, and `SUPER+K` opens it.
