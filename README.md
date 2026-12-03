# whalewatch

Watch big Hyperliquid wallets — positions, balances, staking, money
moves — plus the HYPE buyback tracker and full market charts, all in
one app. Runs entirely on your computer; your data never leaves your
machine. No accounts, no sign-up, nothing to configure — everything
works out of the box using free public data.

## Start it

**Double-click `Whalewatch`** in the folder you unzipped — it is the
only visible file, everything else lives in a hidden folder.

- Linux may ask once — click **"Trust and Launch"** (or right-click
  → "Allow Launching" if double-click opens it as text).
- The app opens in its own window when possible, otherwise in your
  default browser — same app either way.
- The first launch adds **Whalewatch to your app menu** (plus a
  browser-mode entry and an uninstaller), so you can delete the
  unzipped folder afterwards.
- To quit: the **⏻ quit** button in the app, or close the window.

Opening it again while it's already running just opens a tab on the
same instance — it can't double-start.

---

## The four pages

### ◉ Whales — the watchlist

- **+ Add wallet** — paste any `0x…` address, label it, pick what to
  track (perp, spot, staking, HyperEVM, Arbitrum)
- **Click a row** — positions, balances, all-time trade profile
- **Click a sparkline** — fullscreen equity curve for that wallet,
  built from recorded history (grows the longer the app runs)
- Right panel — the Assistance Fund pipeline and the live event feed
  (liquidation-risk warnings, big moves, buyback fills)

### ↻ Buybacks — the HYPE buyback tracker

Tracks the Assistance Fund, which market-buys HYPE with trading fees.

- Stat cards: total spent · HYPE accumulated · average purchase cost ·
  today · rolling 24h · % of max supply · 30d average
- Four charts: accumulation, daily USD, average price (daily vs
  cumulative), daily HYPE
- **Click any chart for fullscreen**, then: mouse wheel = zoom,
  drag = pan, double-click = reset
- **⬇ csv** downloads the full daily series
- History is exact fill-level data since May 2025, live-updated as
  new fills land. Earlier history uses a calibrated price model
  (noted at the bottom of the page)

### ↗ Charts — every Hyperliquid market

- Type in the search box: **934+ assets across 12 exchanges-within-
  the-exchange** — crypto perps and spot, plus stocks (TSLA, NVDA,
  AAPL…), commodities (GOLD, SILVER, BRENTOIL), indexes (SP500,
  XYZ100), forex (EUR, JPY) and pre-IPO markets (SpaceX, OpenAI)
- **☆ star** favorites — they become quick-jump chips below the bar
- **⊞ grid** — 2×2 mini-charts of your first four favorites
- Crosshair follows the mouse with OHLC + volume readout
- Candle intervals 15m/1h/4h/1D, ranges 1D/1W/1M/6M — all remembered
- **⬇ csv** downloads the candles you're looking at

### ⚙ Settings — controls + connection usage

- **Update interval** — how often wallets and buybacks refresh
  (1 min to 24 hours). Slower = fewer API calls; no buyback fills are
  ever lost even at 24h (the exchange keeps a ~9-day buffer and the
  app backfills gaps automatically)
- **Connection usage** — live counters: calls/min, per-endpoint
  breakdown, errors. whalewatch uses plain REST polling with **zero
  websocket connections** — see exactly what it costs

### Extras

- **♪ alerts** (top bar) — sound + desktop notification when a
  buyback fires or a tracked whale makes a big move
- **Keyboard** — `1 2 3 4` switch pages, `/` jumps to asset search
  on the Charts page
- **Theme** — ☾ in the sidebar toggles light/dark

---

## Troubleshooting

**The app opens in the browser instead of its own window**
The windowed mode needs WebKitGTK. The .deb installer pulls it in
automatically — but if you installed with `dpkg -i`, dependencies
don't auto-install. Fix:
`sudo apt install gir1.2-webkit2-4.1` then relaunch.
The exact reason is always logged in
`~/.local/share/whalewatch/data/launch.log`. Browser mode is fully
functional either way — nothing is missing.

**Charts page: search is empty / "loading asset list…" stays**
The asset scan needs to reach `api.hyperliquid.xyz`. If you're behind
a restrictive network/firewall it may take a few seconds (it runs in
parallel and caps itself). Charts still work in the meantime — type a
full ticker like `BTC` or `xyz:GOLD` and press Enter. Once loaded
one time, the list is cached on disk for 24h.

**"whalewatch isn't responding" overlay**
The backend stopped — relaunch the app. The page reconnects by itself.

**Port already in use / nothing opens**
The app picks a free port automatically (8899–8908). If a very old
copy is stuck running, reboot once or run `pkill -f whalewatch`.

**No data anywhere**
Check the machine is online — whales and prices need
`api.hyperliquid.xyz` reachable. Everything else degrades gracefully
except that one endpoint.

**Uninstalling**
App menu → **Uninstall Whalewatch**. Your watchlist and history live
in `~/.local/share/whalewatch/` (or next to the binary for the zip)
and are kept — delete that folder too for a complete wipe.

## Privacy & security

- whalewatch is **read-only**: it watches public blockchain data.
  It never asks for private keys or seed phrases — there is nothing
  in it that can move money. Anyone asking for your keys is not us.
- No telemetry, no accounts, no tracking. All data stays in the data
  folder on your machine.
- The app listens only on `127.0.0.1` (your own computer) — it is
  not reachable from the network or the internet.

## Advanced (safe to ignore)

    ./whalewatch --port 8080     # different port
    ./whalewatch --no-browser    # don't auto-open a browser
    WHALEWATCH_PORT=8080         # port via environment

Per-wallet all-time trade summaries are enhanced by an optional
HypeDexer key — set `HYPEDEXER_API_KEY` or put it in
`~/.config/hypedexer.env`. Everything else works without it.

Keep the watchlist under ~50 wallets — public rate limits are on
your connection, not ours.
