#!/bin/sh
# Whalewatch launcher — app window when the machine can run it,
# browser otherwise. The windowed binary needs glibc>=2.35; on older
# systems it dies at startup, so we watch it for a moment and fall
# back to the lean binary (glibc>=2.17, browser UI) if it doesn't
# survive.
DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -x "$DIR/whalewatch-window" ]; then
  "$DIR/whalewatch-window" --window "$@" &
  pid=$!
  sleep 3
  if kill -0 "$pid" 2>/dev/null; then
    exit 0
  fi
  wait "$pid" 2>/dev/null
fi
exec "$DIR/whalewatch" "$@"
