#!/bin/sh
# Whalewatch — one-time menu install (runs automatically on first
# launch from the folder launcher, or by hand: sh install-app.sh).
# Copies the app to ~/Applications and creates menu entries:
# Whalewatch (window), Whalewatch (browser), Uninstall Whalewatch.
# Afterwards the download folder can be deleted.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/Applications/whalewatch"
MENU="$HOME/.local/share/applications"
mkdir -p "$APP" "$MENU"
cp "$SRC/whalewatch" "$SRC/whalewatch-window" "$SRC/launch.sh" \
   "$SRC/icon.png" "$APP/" 2>/dev/null || cp "$SRC/whalewatch" "$SRC/icon.png" "$APP/"
chmod +x "$APP/whalewatch" "$APP/launch.sh" 2>/dev/null || true
[ -f "$APP/whalewatch-window" ] && chmod +x "$APP/whalewatch-window"

cat > "$APP/uninstall.sh" <<'UEOF'
#!/bin/sh
# removes the app + menu entries; keeps your wallet data in
# ~/.local/share/whalewatch (delete that folder too for a full wipe)
rm -rf "$HOME/Applications/whalewatch"
rm -f "$HOME/.local/share/applications/whalewatch.desktop" \
      "$HOME/.local/share/applications/whalewatch-browser.desktop" \
      "$HOME/.local/share/applications/whalewatch-uninstall.desktop"
echo "Whalewatch removed (wallet data kept in ~/.local/share/whalewatch)"
UEOF
chmod +x "$APP/uninstall.sh"

cat > "$MENU/whalewatch.desktop" <<DEOF
[Desktop Entry]
Type=Application
Name=Whalewatch
Comment=Hyperliquid wallet monitor
Exec=$APP/launch.sh
Icon=$APP/icon.png
Terminal=false
Categories=Network;Utility;Finance;
DEOF
cat > "$MENU/whalewatch-browser.desktop" <<DEOF
[Desktop Entry]
Type=Application
Name=Whalewatch (browser)
Comment=Whalewatch — open in your web browser instead of a window
Exec=$APP/whalewatch
Icon=$APP/icon.png
Terminal=false
Categories=Network;Utility;Finance;
DEOF
cat > "$MENU/whalewatch-uninstall.desktop" <<DEOF
[Desktop Entry]
Type=Application
Name=Uninstall Whalewatch
Comment=Remove Whalewatch from this computer
Exec=$APP/uninstall.sh
Icon=$APP/icon.png
Terminal=false
Categories=Settings;
DEOF
echo "Whalewatch is in your app menu — the download folder can be deleted."
