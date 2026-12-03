# building whalewatch for windows / mac

the app is python + a local web ui. you build ON the target machine
(packaged apps can't cross-compile). easiest path: paste this whole
folder to the machine, then ask any ai assistant or follow the steps.

## windows
1. install python 3.11+ from python.org — TICK "add python to PATH"
2. double-click `build-windows.bat` (or run it in a terminal)
3. result: `dist\whalewatch.exe` — one file, runs the full app in a
   native window. copy it anywhere; data lives in %APPDATA%\whalewatch
4. first run: smartscreen may warn (unsigned app) — "more info" → "run anyway"

## mac
1. install python: `brew install python` (or python.org installer)
2. run: `sh build-macos.sh`
3. result: `dist/whalewatch` — double-click; first run use
   right-click → open (gatekeeper, unsigned app)
4. data lives in ~/Library/Application Support/whalewatch

## notes for the ai assistant helping you
- entry point is whalewatch.py; stdlib-only at runtime, no pip deps
- windowed mode uses pywebview on win/mac (native webview), linux uses
  direct webkitgtk — all already wired, don't restructure it
- build flags that matter: --add-data for static/ and whales.toml,
  --collect-all webview, --windowed (no console)
- if the window fails, browser mode is the automatic fallback —
  the app is fully functional either way, it just opens in the browser
- verify: run the exe, whales page should populate in seconds;
  settings page shows the version
