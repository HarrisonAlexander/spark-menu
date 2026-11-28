#!/usr/bin/env bash
# Install Spark Menu: ~/.local/bin/spark-menu, SUPER+K (keybindings) and SUPER+SPACE (launcher).
# Adds nothing to autostart.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MEDIA=org.gnome.settings-daemon.plugins.media-keys
WM=org.gnome.desktop.wm.keybindings
BASE=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings

if [[ -e $HOME/.local/state/omarchy-tiling/active ]]; then
  echo "warning: Omarchy tiling is ON; its snapshot predates these shortcuts, so \`omarchy-tiling off\` will remove them. Run install.sh again after \`omarchy-tiling off\`." >&2
fi

chmod +x "$REPO/bin/spark-menu"
mkdir -p "$HOME/.local/bin"
ln -sfn "$REPO/bin/spark-menu" "$HOME/.local/bin/spark-menu"

# add_shortcut <dir-name> <name> <command> <binding>
add_shortcut() {
  local path="$BASE/$1/" list kb
  list=$(gsettings get $MEDIA custom-keybindings)
  if [[ $list != *"$path"* ]]; then
    if [[ $list == "@as []" || $list == "[]" ]]; then list="['$path']"
    else list="${list%]}, '$path']"; fi
    gsettings set $MEDIA custom-keybindings "$list"
  fi
  kb="$MEDIA.custom-keybinding:$path"
  gsettings set "$kb" name "$2"
  gsettings set "$kb" command "$3"
  gsettings set "$kb" binding "$4"
}

add_shortcut spark-menu-keys "Spark Menu: keybindings" "$HOME/.local/bin/spark-menu keys" "<Super>k"
add_shortcut spark-menu-launch "Spark Menu: launcher" "$HOME/.local/bin/spark-menu launch" "<Super>space"

# GNOME uses <Super>space to switch keyboard layout; give it to the launcher.
current=$(gsettings get $WM switch-input-source)
if [[ $current == *"'<Super>space'"* ]]; then
  new=$(python3 -c 'import ast,sys; t=sys.argv[1]; t=t[4:] if t.startswith("@as ") else t; v=[x for x in ast.literal_eval(t) if x != "<Super>space"]; print(repr(v) if v else "@as []")' "$current")
  gsettings set $WM switch-input-source "$new"
  echo "Moved keyboard-layout switching off SUPER+SPACE (now: $new)."
fi

# Keep Forge from tiling the launcher overlay.
if [[ -f $HOME/.local/share/gnome-shell/extensions/forge@jmmaranan.com/config/windows.json ]]; then
  PYTHONPATH="$REPO" python3 -m spark_menu.launcher.forge_rule || echo "warning: Forge float rule not added" >&2
fi

echo "Installed. SUPER+SPACE opens the launcher; SUPER+K or 'spark-menu keys' opens the keybindings window."
