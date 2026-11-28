# Spark Menu

Keyboard-driven menu for the DGX Spark's GNOME desktop, after Omarchy's
`SUPER+K` / `SUPER+SPACE` menus. The `SUPER+K` window lists every live
shortcut (GNOME, Forge tiling, custom, dock), grouped and searchable, and
lets you change them.

    bash install.sh            # ~/.local/bin/spark-menu + SUPER+K (no autostart)
    spark-menu keys            # window   (or SUPER+K, or `omarchy-tiling keys`)
    spark-menu keys --print    # terminal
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

Layout: `spark_menu/keymap/` reads, checks and writes shortcuts (no GTK);
`spark_menu/app/` is the GTK4/libadwaita window and dialogs. Specs and plans
live in `docs/superpowers/`.

Next: (C) `SUPER+SPACE` launcher.
Note: GNOME binds `SUPER+SPACE` to keyboard-layout switching today.
