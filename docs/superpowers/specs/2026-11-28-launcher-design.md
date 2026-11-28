# Spark Menu — v3: SUPER+SPACE launcher

Date: 2026-11-28 · Box: DGX Spark (aarch64, Ubuntu 24.04, GNOME 46 on **X11**, reached over RustDesk)
Builds on v1 (cheat sheet) and v2 (keybinding manager).

## Goal

An Omarchy-style menu on `SUPER+SPACE`: a centred box with a search field and
a small category tree — **Apps**, **Keybindings**, **Tiling**, **System** —
navigated by keyboard, with search across everything.

## Non-goals (v3)

- User-defined commands / config file, Install/Remove/Update/Appearance menus.
- Staying resident between presses (each press starts fresh; measured cold
  load of GTK + apps + shortcuts ≈ 0.14 s).
- Anything at login. Changing `omarchy-tiling`.

## Decisions

| Decision | Choice |
|---|---|
| Contents | Apps, System actions, Keybindings, Tiling on/off |
| Look | Omarchy-style: dimmed full-screen overlay, centred box, categories, search across all |
| Implementation | Part of Spark Menu: `spark-menu launch`, separate GApplication id `dev.spark.Launcher` |
| Lifetime | Fresh process per press; exits after running an item or closing |
| Key | `SUPER+SPACE` custom keybinding; `<Super>space` removed from `switch-input-source` (only one layout, `us`, is configured) |

## Behaviour

### Window

- A full-screen, undecorated, see-through window (dim backdrop) with a
  centred box ~560 px wide: search entry on top, list below. Full-screen is
  used because GTK 4 cannot position a borderless window on X11.
- Search entry focused on open; typing filters immediately.
- Closes on: Escape, a click on the backdrop outside the box, losing focus,
  or a second `SUPER+SPACE` (activating the running instance closes it).
- With tiling ON, the window must not be tiled by Forge. Verify; if Forge
  tiles it, add a float rule for its window class (`dev.spark.Launcher`) to
  Forge's user window config `~/.config/forge/config/windows.json`, merging
  with existing content.

### Tree

| Top-level row | Enter |
|---|---|
| **Apps ›** | submenu: all apps GNOME would show (`Gio.AppInfo.should_show()`), sorted by name, with icons |
| **Keybindings** (tag `SUPER+K`) | runs `spark-menu keys` |
| **Tiling ›** (tag `ON`/`OFF`) | submenu: **Turn tiling on** (`omarchy-tiling on`) when OFF, or **Turn tiling off** (`omarchy-tiling off`) when ON; **Tiling keys** (`spark-menu keys`) |
| **System ›** | Lock (`loginctl lock-session`), Suspend (`systemctl suspend`, confirm with RustDesk warning), Log out (`gnome-session-quit --logout --no-prompt`, confirm), Reboot (`systemctl reboot`, confirm), Shut down (`systemctl poweroff`, confirm with RustDesk warning) |

- The Tiling row is omitted when `omarchy-tiling` is not on `PATH`
  (`~/.local/bin/omarchy-tiling`) or Forge is not installed.
- ON/OFF uses the same check as the SUPER+K window (`sources.tiling_active`).
- Commands are argument lists (no shell). `spark-menu` and `omarchy-tiling`
  are resolved via `PATH`, falling back to `~/.local/bin/<name>`.

### Keys

- ↑/↓ move the selection; Enter opens a group or runs an action.
- Backspace with an empty search goes up one level (no-op at top).
- Escape closes the launcher (also when inside a submenu).
- Mouse: click a row = Enter.

### Search

- Non-empty query → flat result list of every **action** (leaf) in the whole
  tree, including apps; groups themselves are not results.
- Each result shows its location tag, e.g. "Firefox · App", "Reboot · System",
  "Turn tiling on · Tiling".
- Matching is case-insensitive over the label, and for apps also the generic
  name and keywords. Every whitespace-separated term must match.
- Ranking per item (best of its fields): label starts with the query (0) <
  a word in the label starts with it (1) < label contains it (2) < only a
  keyword/generic name matches (3); ties by label alphabetical.
- Clearing the search returns to the level you were on.

### Confirmations

Log out, Suspend, Reboot and Shut down replace the list with a confirm row
inside the box: "<Action>? Enter = yes, Esc = no". Shut down adds: "You reach
the Spark over RustDesk. Once it is off, someone has to press its power
button." Suspend adds a similar warning (someone may have to wake it).
Enter auto-repeat never confirms: Enter must be released after the confirm (or
a new level) appears, and a confirm ignores Enter for 250 ms (`EnterGate`).
Esc in the confirm returns to the list (does not close the launcher).

### Running

- The window hides before anything runs.
- Apps: launched with `Gio.AppInfo.launch`; then the launcher quits.
- Actions: spawned detached. For `omarchy-tiling on|off`, the process waits
  for the command to finish; on non-zero exit it runs
  `notify-send "Spark Menu" "<command> failed: <first stderr line>"`, then quits.
  Other actions quit right after spawning.
- Spawn failure (command missing, app launch error) → `notify-send` with the error.

### SUPER+SPACE

`install.sh`, idempotently:
- adds custom keybinding path `…/custom-keybindings/spark-menu-launch/`
  (name "Spark Menu: launcher", command `$HOME/.local/bin/spark-menu launch`,
  binding `<Super>space`), appending the path to `custom-keybindings` only if missing;
- removes `<Super>space` from `org.gnome.desktop.wm.keybindings switch-input-source`
  if present, keeping the other values (e.g. `XF86Keyboard`);
- keeps the existing tiling-ON warning (the omarchy-tiling snapshot holds the
  custom-keybindings list, so `off` would drop a path added while ON).

## Architecture

```
spark_menu/launcher/          (no GTK, no Gio)
  items.py    AppData(id, name, icon, generic, keywords) ; Item(...) ; build_tree(apps, tiling) -> Item
  actions.py  Command specs per action; resolve(name) via PATH or ~/.local/bin
  search.py   search(root, query) -> list[Item]   (ranked leaves)
  nav.py      Nav(root): level, enter(item), back(), visible(query) -> list[Item]
spark_menu/app/
  apps.py     Gio: list installed apps -> AppData ; launch(app_id)
  launcher.py LauncherApp (dev.spark.Launcher) + LauncherWindow (overlay, box, list, confirm row)
spark_menu/cli.py  `spark-menu launch`
install.sh         SUPER+SPACE + input-source key change
```

`Item`: `id`, `label`, `icon` (icon name), `tag` (right-side text), `kind`
(`"group"` or `"action"`), `children` (groups), `command` (argv list or
`None`), `app_id` (apps), `confirm` (text or `None`), `keywords` (tuple),
`location` (e.g. "App", "System").

`tiling` argument to `build_tree`: `None` (hide Tiling), `True` (ON), `False` (OFF).

## Error handling

| Situation | Behaviour |
|---|---|
| App launch fails | notification naming the app |
| Command missing / exits non-zero (tiling) | notification with the error |
| `omarchy-tiling` or Forge missing | Tiling row hidden |
| No display | `spark-menu launch` prints an error, exit code 1 |
| `notify-send` missing | error printed to stderr |

## Testing

- **pytest** (no GTK; a fake spawner records argv instead of running):
  `build_tree` with tiling None/True/False; Apps sorted; System confirm texts
  (RustDesk warning on Shut down); `search` ranking order and keyword match,
  multi-term; `Nav` enter/back/visible, search across levels, back at top is a
  no-op; command resolution via PATH and the `~/.local/bin` fallback; exact
  argv of every action.
- **By hand at the desktop:** SUPER+SPACE opens, second press closes; search
  "browser" finds the browser; launch an app; Lock; Reboot confirm opens and
  Esc cancels; (only if the user wants) Turn tiling on from the menu and check
  the launcher isn't tiled; `SUPER+K` still works; keyboard layout key
  unaffected.
