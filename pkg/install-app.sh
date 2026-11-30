#!/bin/sh
# Whalewatch — one-time menu install (runs automatically on first
# launch from the folder launcher, or by hand: sh install-app.sh).
# Copies the app to ~/Applications and puts Whalewatch in your app
# menu with its icon — afterwards the download folder can be deleted.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/Applications/whalewatch"
mkdir -p "$APP" "$HOME/.local/share/applications"
cp "$SRC/whalewatch" "$SRC/icon.png" "$APP/"
chmod +x "$APP/whalewatch"
cat > "$HOME/.local/share/applications/whalewatch.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Whalewatch
Comment=Hyperliquid wallet monitor
Exec=$APP/whalewatch
Icon=$APP/icon.png
Terminal=true
Categories=Network;Utility;Finance;
EOF
echo "Whalewatch is in your app menu — the download folder can be deleted."
