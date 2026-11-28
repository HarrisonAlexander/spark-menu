# Spark Menu

Keyboard-driven menu for the DGX Spark's GNOME desktop, after Omarchy's
`SUPER+K` / `SUPER+SPACE` menus. v1 is the **keybinding cheat sheet**: every
live shortcut (GNOME, Forge tiling, custom, dock), grouped and searchable.

    bash install.sh            # ~/.local/bin/spark-menu + SUPER+K (no autostart)
    spark-menu keys            # window   (or SUPER+K, or `omarchy-tiling keys`)
    spark-menu keys --print    # terminal
    python3 -m pytest          # tests (needs python3-pytest)

Layout: `spark_menu/keymap/` reads and describes shortcuts (no GTK);
`spark_menu/app/` is the GTK4/libadwaita window. Specs and plans live in
`docs/superpowers/`.

Next: (B) keybinding manager (edit, conflicts), (C) `SUPER+SPACE` launcher.
Note: GNOME binds `SUPER+SPACE` to keyboard-layout switching today.
