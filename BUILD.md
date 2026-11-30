# whalewatch — build & release guide

## What this zip is

Source package for the standalone product. Not the customer zip —
this is what YOU build the customer zip from.

    whalewatch.py    single-file server, Python 3.11+, stdlib only
    static/          UI (index.html, style.css, shell.css, shell.js)
    whales.toml      default watchlist (ships with the product)
    data/            runtime dir — history + events persist here
    README.md        customer-facing run + optional HypeDexer key
    BUILD.md         this file

## Customer package layout (what ships)

    Whalewatch.desktop    ← the ONLY visible file; double-click = run
    .whalewatch-app/      hidden folder with everything else:
        whalewatch          PyInstaller binary
        icon.png            app icon
        install-app.sh      installs ~/Applications + menu entry
        README.md           plain-language docs

The .desktop (%k trick) cd's into .whalewatch-app/, runs
install-app.sh (idempotent — adds a proper app-menu entry with icon
so the zip folder is disposable), then execs the binary. GNOME shows
a one-time "Trust and Launch" prompt, KDE runs directly.
Terminal=true keeps a closable console window (how the user quits).
whales.toml + data/ self-seed INSIDE .whalewatch-app/ — the top
level stays at one file forever.

static/ + whales.toml are BUNDLED in the binary; watchlist edits and
history persist across runs.

## Build — just run ./build.sh

Default path is a DOCKER compat build: ubuntu:22.04 container +
python-build-standalone CPython 3.12 (shared libpython, glibc 2.17
target). Result: ~32MB binary that runs on ANY modern Linux —
building on the host instead produces glibc>=2.38 binaries that die
on Ubuntu 22.04 / Mint 21 / Debian 12 (learned the hard way).

    ./build.sh             # everything: lean zip binary (glibc>=2.17)
                           # + windowed .deb binary (glibc>=2.35) +
                           # zip + .deb, all in dist/

Equivalent Windows/macOS builds happen on their own machines with
the same PyInstaller flags (see build.sh); Windows adds --windowed
(no console) + --icon, macOS needs codesign/notarize before sale.

## Implemented since the first verified build

- Auto-open browser on start + --no-browser (was already in)
- Spot USD pricing — spotMetaAndAssetCtxs merged into the mids map so
  spot-only tokens (PURR, BRIDGE, …) price instead of showing "—"
- jsonl log rotation — whale_history/whale_events rewrite to their
  load-window once past 2MB instead of growing forever
- favicon.svg + /favicon.ico route (kills the console 404)
- HypeDexer pacing race fixed (sleep moved inside the lock)

## The .deb (the shipped Linux product) — windowed binary

dist/whalewatch_1.0.0_amd64.deb is THE customer file: double-click →
installer → app-menu entry → `whalewatch --window` → native window.
It carries dist/whalewatch-window, built by whalewatch-window.spec in
the same jammy container using SYSTEM python 3.10 (gi is a system
extension the standalone python can't import; tomli shim covers
tomllib). Rules that make it work — don't regress:

- The spec drops EVERY gtk/glib/system .so and every .typelib from
  the bundle. Host-targeted libs (WebKit, GTK) must come from the
  target machine — bundled jammy copies shadow newer host libs →
  undefined symbols, WebKit dlopen fails silently.
- whalewatch.py sets GDK_BACKEND=x11 before importing webview —
  GTK3/Wayland get_monitor(0) returns None on modern GNOME and
  crashes pywebview init.
- Any windowed failure falls back to browser-open — the app works
  for everyone either way (single-instance guard + ⏻ quit still
  apply). deb control Recommends gir1.2-webkit2-4.1|4.0 so windowed
  mode works on apt-installed machines.
- Menu entry is Terminal=false — the window IS the app; browser
  fallback still works headless.

Zips can NOT do click-to-run on modern Ubuntu (GNOME Files dropped
.desktop launching) — the .deb is the only real click-install; the
zip remains for non-Debian distros / manual users.

Windows uses built-in WebView2; macOS uses WebKit — build on their
own machines with the matching flags.

## Optional Gumroad license gate (built, OFF by default)

Gate activates only when a product id is present — env
`WHALEWATCH_GUMROAD_PRODUCT` for testing, or hardcode the
`GUMROAD_PRODUCT` constant in whalewatch.py for the paid build. Free
release ships it empty: every endpoint open, no license UI.

When on: all /api/* return 402 until POST /api/license verifies the
key against Gumroad /v2/licenses/verify (increment_uses_count=false),
grant cached in data/license.json — offline later runs still work.
UI shows an unlock overlay automatically.

Test without a real product:
    WHALEWATCH_GUMROAD_PRODUCT=test123 ./whalewatch
    # gate appears; any key fails (Gumroad 404/invalid) — to test the
    # happy path you need a real listing + issued key

## Still not shipping

- Ledger events (AF inflow senders) are LOCAL-collector-only —
  deliberately not shipped; feature list should not promise them.

## Release plan (decided)

- Free for first ~500 downloads, then paid — Gumroad free listing
  counts downloads, flips to paid later, keeps customer emails.
- User's PC/IP does all data fetching; no telemetry home.
- Site: procripiq.github.io links to the Gumroad listing.
