#!/bin/sh
# whalewatch mac build — run on a mac with python 3.11+ (brew install python)
set -e
python3 -m pip install --upgrade pyinstaller pywebview pyobjc
python3 -m PyInstaller --noconfirm --onefile --windowed --name whalewatch \
  --add-data "static:static" --add-data "whales.toml:." \
  --collect-all webview whalewatch.py
echo
echo "DONE: dist/whalewatch — double-click to run."
echo "first run: right-click -> open (gatekeeper prompt) since it's unsigned"
