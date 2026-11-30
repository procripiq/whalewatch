# whalewatch

Watch big Hyperliquid wallets — positions, balances, staking, money
moves — in one page. Runs entirely on your computer; your data never
leaves your machine.

## Start it

**Double-click `Whalewatch`** in the folder you unzipped — it is the
only file you can see, everything else lives in a hidden folder.

- Linux may ask once — click **"Trust and Launch"** (or right-click
  → "Allow Launching" if double-click opens it as text).
- A small terminal window opens, then your browser opens to the app.
- Whalewatch runs while that terminal window is open. To quit, use
  the **⏻ quit** button in the app (top right) — or close the
  terminal window.
- The first launch also adds **Whalewatch to your app menu** (with its
  icon), so from then on you can start it from the menu and delete
  the unzipped folder.

No browser tab appeared? Open http://127.0.0.1:8899 yourself — the
app is already running. (Opening it again while running just gives
you a second tab on the same app — it can't double-start.)

## Use it

- **+ Add wallet** — paste any `0x…` address, give it a label, pick
  what to track (perp, spot, staking, HyperEVM, Arbitrum)
- **Click a row** — opens positions, balances, and the all-time
  profile for that wallet
- **Right panel** — the Assistance Fund pipeline + a live event feed
  (liq-risk warnings, big moves, buybacks)
- `whales.toml` next to the binary is your watchlist — the app
  rewrites it when you add/edit; `data/` keeps history across
  restarts. Both recreate while the app is running — quit the app
  first if you want them gone for good

## Advanced (safe to ignore)

    ./whalewatch --port 8080     # different port
    ./whalewatch --no-browser    # don't auto-open a browser
    WHALEWATCH_PORT=8080         # port via environment

Per-wallet all-time trade summaries need your own HypeDexer key —
set `HYPEDEXER_API_KEY` or put it in `~/.config/hypedexer.env`.
Everything else works without it.

Keep the watchlist under ~50 wallets and the poll cadence at 15s or
more — public RPC rate limits are on your connection, not ours.
