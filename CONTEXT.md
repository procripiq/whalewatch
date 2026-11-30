# CONTEXT — read this first (for the next developer/AI session)

## What this project is

`whalewatch` — a standalone Hyperliquid wallet monitor, extracted
from a larger private trading-fleet dashboard (`hl-bot-clone`) on
2026-11-30 to be sold as a downloadable product.

It is ONE Python file (`whalewatch.py`, stdlib-only, Python 3.11+)
plus a static UI (`static/`). No dependencies, no database — state
persists to `data/*.jsonl` next to the binary.

Run from source:  `python3 whalewatch.py` → http://127.0.0.1:8899

## Where it came from

Original code lives in `dash/server.py` of the private repo
`nightshift` (local clone: `~/Desktop/hl-bot-clone`). The whale
subsystem (`_whale_*` functions, `api_whales`, `api_whales_update`,
`api_whale_profile`) was lifted ~95% verbatim; the fleet parts
(bot table, SSH tunnels, report, gateways, acct collector) were
deliberately dropped.

## Current state — WORKING, tested

- Customer zip (2026-11-30): ONE visible file — Whalewatch.desktop —
  plus hidden .whalewatch-app/ (binary, icon, install-app.sh, README).
  Double-click → GNOME "Trust and Launch"/KDE direct → install-app.sh
  writes a real app-menu entry (~/Applications + icon), then binary
  runs; whales.toml+data self-seed inside the hidden dir. Verified
  via gio launch end-to-end (menu entry created, binds free port).
- UI resilience: offline overlay after 2 failed polls (dead-server
  tab explains itself + self-reconnects); ⏻ quit button →
  POST /api/shutdown → os._exit; /api/ping probe + single-instance
  check (2nd launch just opens a tab on the live one — stops
  duplicate data/ dirs + port fights).
- DEB package built: whalewatch_1.0.0_amd64.deb — installs to
  /opt/whalewatch + menu entry; for NON-writable RUN_DIR the binary
  falls back to XDG (~/.local/share/whalewatch) for whales.toml +
  data. THE average-person path on Ubuntu/Mint/Debian: double-click
  .deb → installer → menu. The .desktop-in-zip path fails when
  extractors strip the exec bit (GNOME opens it as text — seen in
  the field 2026-11-30).
- Binary is a DOCKER compat build (ubuntu:22.04 + python-build-
  standalone CPython 3.12) — needs only glibc>=2.17. Building on the
  host makes glibc>=2.38 binaries that die on Ubuntu 22.04/Mint/Debian12.
- static/ and whales.toml are BUNDLED; the binary self-seeds
  whales.toml + data/ next to itself on first run.
- 2026-11-30 second pass — built + binary re-verified (9.3MB):
  * spot USD pricing via spotMetaAndAssetCtxs — GOTCHAS FOUND: (a)
    ctxs[] is indexed by universe.index, NOT array position (zip()
    misaligns — HYPE priced $0.06, BRIDGE $3130); (b) token names
    collide (six "BRIDGE"s) so prices key by "#<token index>" from
    the balance's `token` field, name keys only for perps/HYPE
  * jsonl rotation: whale_history/whale_events trim to their read
    windows past 2MB (bounded growth for 24/7 runs)
  * `--window` flag → pywebview native window (server on daemon
    thread, webview on main). Standard build excludes webview
    (--exclude-module, exits with clear msg); ./build.sh --webview
    makes a separate dist/whalewatch-window (~150MB w/ GTK).
    Windows/macOS windowed builds happen on their own machines —
    Linux GTK bundling is fragile, ship browser build there
  * OPTIONAL Gumroad gate — off unless GUMROAD_PRODUCT const or
    WHALEWATCH_GUMROAD_PRODUCT env set; 402s all /api/* until
    POST /api/license verifies; grant cached data/license.json; UI
    overlay in index.html. Free release keeps it empty. Verified:
    402 flow + bad-key error path
  * favicon.svg + route; dead sqlite3/subprocess imports dropped;
    hd pacing sleep moved inside lock; build.sh added (venv boot-
    straps get-pip — Ubuntu pythons lack ensurepip)
- Fixes already in (do not regress):
  * `SSL_CERT_FILE` forced to bundled `cacert.pem` when frozen —
    without it foreign machines get CERTIFICATE_VERIFY_FAILED on
    every HTTPS call
  * port bind tries 8899→8908, opens browser to the ACTUAL bound
    port — a blind `webbrowser.open(:8899)` showed "not found"
    when the port was taken
  * auto-open browser via `threading.Timer + webbrowser.open`;
    `--no-browser` flag for headless
  * profile endpoint returns the cached object directly (an earlier
    `obj, code = ...` unpack crashed it)
  * `BASE` split into RUN_DIR (writable, next to exe) vs RES_DIR
    (bundle) — watchlist edits + data persist across runs

## The plan (agreed with the owner)

1. FREE for the first ~500 downloads, then paid — via a Gumroad
   listing (counts downloads, flips to paid, keeps customer emails).
   Link from procripiq.github.io (the public site).
2. "App feel": the current build auto-opens a browser — next step is
   a pywebview native window (`--windowed` on Windows, no console).
3. Optional Gumroad license check on first run — decided OPTIONAL,
   not built yet.
4. Per-OS builds needed on their own machines: Windows + macOS
   (PyInstaller cannot cross-compile). macOS needs
   codesign/notarize before sale.
5. Do NOT promise "ledger" events (AF inflow senders) — they came
   from a private collector feed that is not shipped.

## Deliberate scope cuts — keep it honest

- No telemetry, no phone-home, no update check. User data stays on
  their disk. This is a selling point, don't add analytics.
- HypeDexer whale profiles are OPTIONAL (user's own API key).
- The watchlist UI caps nothing, but README should warn against
  >50 wallets / <15s poll (public RPC rate limits are the user's
  problem, not ours — that's the architecture).
- Price the product for "browser opens into the app", not a native
  GUI rewrite. Tkinter/Qt was considered and rejected as worse.


- 2026-11-30 (late): the .deb now ships the WINDOWED binary
  (dist/whalewatch-window): pywebview+gi bundled via
  whalewatch-window.spec, built in ubuntu:22.04 with system python
  3.10 (tomli shim added for tomllib). `--window` opens a real
  app window and falls back to browser-open when WebKit is absent —
  the deb menu entry uses `whalewatch --window`, Terminal=false.
  Two hard-won gotchas: (1) the spec MUST drop every GTK/system .so
  and every .typelib from the bundle (bundled jammy libglib/
  libstdc++/libsystemd shadow newer host libs → undefined symbols,
  broken WebKit dlopen); (2) GDK_BACKEND=x11 is set before importing
  webview because GTK3/Wayland get_monitor(0) returns None on
  GNOME>=43 and crashes pywebview init. Desktop Files can't launch
  .desktop click-files anymore (GNOME removed it) — zips can't do
  click-to-run on modern Ubuntu; the .deb is the only true
  click-install. deb control Recommends gir1.2-webkit2-4.1|4.0 so
  the window works on apt-installed machines.
