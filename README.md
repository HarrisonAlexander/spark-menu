# Spark Menu

Keyboard-driven menus for the DGX Spark's GNOME desktop, after Omarchy's
`SUPER+K` (keybindings) and `SUPER+SPACE` (launcher) menus. The `SUPER+K` window lists every live
shortcut (GNOME, Forge tiling, custom, dock), grouped and searchable, and
lets you change them.

    bash install.sh            # ~/.local/bin/spark-menu + SUPER+K + SUPER+SPACE (no autostart)
    spark-menu keys            # window   (or SUPER+K, or `omarchy-tiling keys`)
    spark-menu keys --print    # terminal
    spark-menu launch          # SUPER+SPACE launcher: Apps, Keybindings, Tiling, System
    python3 -m pytest          # tests (needs python3-pytest)

Editing: click a row to set, add, remove, clear or reset its keys (or type
them, e.g. `super+shift+left`); **+** adds a custom command shortcut.
⚠ marks clashes (the **Clashes** toggle shows only those); **Unassigned**
shows shortcuts with no keys. 🔒 rows can't be edited: Forge tiling keys and
dock keys always, and while tiling is ON the GNOME keys `omarchy-tiling` has
borrowed (adding/deleting custom shortcuts waits for tiling OFF too). The
Omarchy terminal shortcut (SUPER+RETURN, from `omarchy-tiling`) is always
locked. "While tiling is ON" really means while `omarchy-tiling` has a restore
pending (its marker file exists), even if Forge itself is disabled.

A key on its own can't be bound (it would stop typing that key everywhere):
include Super, Ctrl or Alt. F-keys, media keys (XF86...), Print, Pause,
Scroll Lock and Menu are fine bare.

Changes apply to your live GNOME settings immediately; **Reset** restores
GNOME's default for that shortcut.

Launcher (`SUPER+SPACE`): type to search every app and action; ↑/↓ and Enter;
Backspace on an empty search goes back; Esc or a click outside closes it.
Log out / Suspend / Reboot / Shut down ask first. System also has
Show / Hide dock (enables or disables the Ubuntu Dock extension). `install.sh` moves GNOME's
keyboard-layout switch off `SUPER+SPACE` (the layout key still works) and
adds a Forge float rule (`~/.config/forge/config/windows.json`, backup
`*.pre-spark-menu`) so the launcher is never tiled.

Layout: `spark_menu/keymap/` (shortcuts) and `spark_menu/launcher/` (menu tree,
search, commands) have no GTK; `spark_menu/app/` holds the windows.
Specs and plans live in `docs/superpowers/`.
