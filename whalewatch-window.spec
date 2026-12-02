# -*- mode: python ; coding: utf-8 -*-
# Windowed build: bundles pywebview + the PyGObject python modules
# so `--window` opens a real app window. Every GTK/glib/system .so
# and every .typelib is EXCLUDED — they must come from the target
# machine's own gir/webkit packages, version-matched by definition.
# (Bundling jammy's stack let it shadow newer host libs → undefined
# symbols.) No gir on the machine → browser fallback in whalewatch.py.
# Kept bundled: only the libs CPython's own modules link against.
import certifi

KEEP = ("libpython", "libssl", "libcrypto", "libz.so", "libbz2",
        "liblzma", "libexpat", "libffi", "libmpdec", "libuuid")

def keep(name):
    if ".so" not in name:
        return True                   # executables / scripts / datas
    if not name.startswith("lib"):
        return True                   # python extension modules
    return name.startswith(KEEP)      # python-core system libs only

a = Analysis(
    ["whalewatch.py"],
    pathex=[],
    binaries=[],
    datas=[("static", "static"), ("whales.toml", "."),
           ("buyback_seed.json", "."),
           (certifi.where(), ".")],
    hiddenimports=["tomli"],
)
a.binaries = [b for b in a.binaries if keep(b[0])]
a.datas = [d for d in a.datas if not d[0].endswith(".typelib")]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="whalewatch-window",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)
