#!/usr/bin/env bash
# Install Spark Menu: ~/.local/bin/spark-menu + SUPER+K. Adds nothing to autostart.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MEDIA=org.gnome.settings-daemon.plugins.media-keys
KB_PATH=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/spark-menu-keys/

if [[ -e $HOME/.local/state/omarchy-tiling/active ]]; then
  echo "warning: Omarchy tiling is ON; its snapshot predates SUPER+K, so \`omarchy-tiling off\` will remove it. Run install.sh again after \`omarchy-tiling off\`." >&2
fi

chmod +x "$REPO/bin/spark-menu"
mkdir -p "$HOME/.local/bin"
ln -sfn "$REPO/bin/spark-menu" "$HOME/.local/bin/spark-menu"

list=$(gsettings get $MEDIA custom-keybindings)
if [[ $list != *"$KB_PATH"* ]]; then
  if [[ $list == "@as []" || $list == "[]" ]]; then list="['$KB_PATH']"
  else list="${list%]}, '$KB_PATH']"; fi
  gsettings set $MEDIA custom-keybindings "$list"
fi
kb="$MEDIA.custom-keybinding:$KB_PATH"
gsettings set "$kb" name "Spark Menu: keybindings"
gsettings set "$kb" command "$HOME/.local/bin/spark-menu keys"
gsettings set "$kb" binding "<Super>k"

echo "Installed. SUPER+K or 'spark-menu keys' opens the cheat sheet; 'spark-menu keys --print' prints it."
