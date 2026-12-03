#!/usr/bin/env bash
# whalewatch build helper — produces the customer zip.
#
#   ./build.sh              # docker builds: lean binary for the zip
#                           # (glibc>=2.17) + windowed binary for the
#                           # .deb (pywebview+gi bundled, glibc>=2.35)
#
# Why docker: PyInstaller binaries inherit the BUILD machine's glibc
# floor — built on this box's 2.43 they die on Ubuntu 22.04/Mint 21/
# Debian 12. The container uses python-build-standalone (glibc 2.17
# target) so customers on anything modern can just run it.
set -euo pipefail
cd "$(dirname "$0")"

# pinned python-build-standalone (uv's builds; shared libpython, glibc2.17)
PBS_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20261124/cpython-3.12.16%2B20261124-x86_64-unknown-linux-gnu-install_only.tar.gz"

docker run --rm -v "$PWD":/src -w /src \
    -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
    -e PBS_URL="$PBS_URL" ubuntu:22.04 bash -c '
set -e
apt-get update -qq && apt-get install -y -qq curl ca-certificates binutils > /dev/null
curl -sSL "$PBS_URL" -o /tmp/py.tar.gz
mkdir -p /opt/py && tar -xzf /tmp/py.tar.gz -C /opt/py
/opt/py/python/bin/python3 -m pip install -q pyinstaller certifi
CACERT=$(/opt/py/python/bin/python3 -c "import certifi; print(certifi.where())")
/opt/py/python/bin/pyinstaller --onefile --name whalewatch --clean -y \
    --exclude-module webview \
    --add-data "static:static" --add-data "whales.toml:." \
    --add-data "buyback_seed.json:." \
    --add-data "$CACERT:." \
    whalewatch.py 2>&1 | tail -5
chown -R "$HOST_UID:$HOST_GID" /src/dist /src/build 2>/dev/null || true
'

# windowed build — the .deb's binary. Bundles pywebview + the gi
# bindings so `--window` opens a real app window (browser fallback
# inside whalewatch.py covers machines without WebKit). Built on
# jammy's system python because gi is a system extension that the
# standalone python can't import — glibc floor 2.35 covers Ubuntu
# 22.04+/Debian 12+/Mint 21+, i.e. anything the .deb realistically
# lands on.
docker run --rm -v "$PWD":/src -w /src \
    -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
    ubuntu:22.04 bash -c '
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq python3 python3-pip \
    binutils python3-gi gir1.2-webkit2-4.1 > /dev/null
pip3 install -q pyinstaller pywebview certifi tomli
pyinstaller whalewatch-window.spec --clean -y 2>&1 | tail -5
chown -R "$HOST_UID:$HOST_GID" /src/dist /src/build 2>/dev/null || true
'

OUT=dist/whalewatch-linux-x86_64
rm -rf "$OUT"
mkdir -p "$OUT/.whalewatch-app"
# ONE visible file: Whalewatch.desktop — at the zip ROOT, no wrapping
# folder, so "extract here" drops the launcher right in front of the
# user like a Windows .exe. First launch also installs a proper
# app-menu entry, so the extracted files are disposable. Everything
# else hides in .whalewatch-app/ (data lands there too, out of sight).
cp pkg/Whalewatch.desktop "$OUT/"
cp dist/whalewatch dist/whalewatch-window README.md pkg/install-app.sh \
    pkg/launch.sh pkg/icon.png "$OUT/.whalewatch-app/"
chmod +x "$OUT/Whalewatch.desktop" "$OUT/.whalewatch-app/install-app.sh"
(cd "$OUT" && zip -qr ../whalewatch-linux-x86_64.zip Whalewatch.desktop .whalewatch-app)

# .deb — the average-person path on Debian/Ubuntu/Mint: double-click
# → software installer → Install → app menu. Installs to /opt; the
# binary falls back to ~/.local/share/whalewatch for whales.toml +
# data when RUN_DIR isn't writable (handled in whalewatch.py).
DEB=dist/debroot
rm -rf "$DEB"
mkdir -p "$DEB/DEBIAN" "$DEB/opt/whalewatch" \
    "$DEB/usr/share/applications" \
    "$DEB/usr/share/icons/hicolor/256x256/apps"
cp pkg/deb/control "$DEB/DEBIAN/"
cp pkg/deb/postinst "$DEB/DEBIAN/"
chmod 755 "$DEB/DEBIAN/postinst"
cp dist/whalewatch-window "$DEB/opt/whalewatch/whalewatch"
cp pkg/icon.png "$DEB/opt/whalewatch/"
cp pkg/deb/whalewatch.desktop pkg/deb/whalewatch-browser.desktop \
    pkg/deb/whalewatch-uninstall.desktop "$DEB/usr/share/applications/"
cp pkg/icon.png "$DEB/usr/share/icons/hicolor/256x256/apps/whalewatch.png"
chmod 755 "$DEB/opt/whalewatch/whalewatch" \
    "$DEB/usr/share/applications/whalewatch.desktop"
dpkg-deb --root-owner-group --build "$DEB" \
    dist/whalewatch_1.1.0_amd64.deb > /dev/null

echo "built: dist/whalewatch (zip, glibc>=2.17, browser-only)"
echo "built: dist/whalewatch-window (deb, glibc>=2.35, window+browser)"
echo "zip:   dist/whalewatch-linux-x86_64.zip"
echo "deb:   dist/whalewatch_1.1.0_amd64.deb"
