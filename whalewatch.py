#!/usr/bin/env python3
"""whalewatch — standalone Hyperliquid wallet monitor.

Track any HL wallet's perp positions (entry/uPnL/leverage/liquidation
distance), spot balances, staking, HyperEVM and Arbitrum USDC — one
unified watchlist page with liq-risk + money-move event alerts.

stdlib-only, Python 3.11+. Data persists to ./data/*.jsonl.

  python3 whalewatch.py [--port 8899]
"""
import json, os, re, sys, threading, time, urllib.request, urllib.parse, webbrowser
try:
    import tomllib                      # python >= 3.11
except ImportError:
    import tomli as tomllib             # 3.10 (windowed build runs jammy's)
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

# Two roots when frozen (PyInstaller onefile):
#   RUN_DIR next to the exe — writable: config + data live here
#   RES_DIR inside the bundle (_MEIPASS) — static/, default whales.toml
if getattr(sys, "frozen", False):
    RUN_DIR = Path(sys.executable).resolve().parent
    RES_DIR = Path(sys._MEIPASS)
    # frozen binaries can't see the host's CA store — the bundled pem
    # is known-good; force it rather than trusting host paths
    os.environ["SSL_CERT_FILE"] = str(RES_DIR / "cacert.pem")
    os.environ["REQUESTS_CA_BUNDLE"] = os.environ["SSL_CERT_FILE"]
else:
    RUN_DIR = RES_DIR = Path(__file__).resolve().parent
# Installed locations (/opt via .deb) aren't user-writable — config +
# data drop to the XDG dir instead of dying on first write
if os.access(RUN_DIR, os.W_OK):
    HOME_DATA = RUN_DIR
elif sys.platform == "win32":
    HOME_DATA = Path(os.environ.get(
        "APPDATA", Path.home() / "AppData" / "Roaming")) / "whalewatch"
elif sys.platform == "darwin":
    HOME_DATA = Path.home() / "Library" / "Application Support" / "whalewatch"
else:
    HOME_DATA = Path(os.environ.get(
        "XDG_DATA_HOME", Path.home() / ".local" / "share")) / "whalewatch"
DATA = Path(os.environ.get("WHALEWATCH_DATA", HOME_DATA / "data"))
STATIC = RES_DIR / "static"
VERSION = "1.1.3"
HL = "https://api.hyperliquid.xyz/info"
HD_BASE = "https://api.hypedexer.com"
HD_ENV = Path.home() / ".config" / "hypedexer.env"

def now_ms():
    return int(time.time() * 1000)

# ---------- outbound API accounting ----------
# pure REST, zero websockets — every outbound call funnels through one
# of these counters so the user can see exactly what the app costs.
_api_stats = {"total": 0, "errors": 0,
              "by_target": {}, "by_type": {},
              "since_ms": now_ms(), "recent": []}   # recent: ts of last 600 calls
_api_lock = threading.Lock()

def _api_count(target, kind, error=False):
    with _api_lock:
        _api_stats["total"] += 1
        if error:
            _api_stats["errors"] += 1
        bt = _api_stats["by_target"]
        bt[target] = bt.get(target, 0) + 1
        bk = _api_stats["by_type"]
        bk[kind] = bk.get(kind, 0) + 1
        _api_stats["recent"].append(now_ms())
        if len(_api_stats["recent"]) > 600:
            del _api_stats["recent"][:-600]

def api_apistats():
    with _api_lock:
        now = now_ms()
        r5 = sum(1 for t in _api_stats["recent"] if t > now - 300_000)
        r60 = sum(1 for t in _api_stats["recent"] if t > now - 3_600_000)
        dsz = 0
        try:
            for p in DATA.glob("**/*"):
                if p.is_file():
                    dsz += p.stat().st_size
        except OSError:
            pass
        return {"version": VERSION, "data_bytes": dsz,
                "data_dir": str(DATA),
                "total": _api_stats["total"], "errors": _api_stats["errors"],
                "by_target": dict(_api_stats["by_target"]),
                "by_type": dict(sorted(_api_stats["by_type"].items(),
                                       key=lambda kv: -kv[1])[:12]),
                "last_5min": r5, "last_hour": r60,
                "per_min": round(r5 / 5, 2),
                "since_ms": _api_stats["since_ms"],
                "websockets": 0,
                "poll_secs": int(load_whales().get("poll_secs", 60)),
                "ts_ms": now}

_rl_lock = threading.Lock()
_rl_state = {"gap": 0.0, "last": 0.0}   # adaptive pacing for api.hyperliquid.xyz

def _rl_pace():
    """serialize outbound HL calls with an adaptive gap: any 429 doubles the
    spacing (up to 8s), sustained success halves it back toward zero. Cheap
    insurance against per-IP rate limits when several tools share the API."""
    with _rl_lock:
        gap = _rl_state["gap"]
        wait = gap - (time.time() - _rl_state["last"])
        if wait > 0:
            time.sleep(wait)
        _rl_state["last"] = time.time()

def _rl_feedback(error_429):
    with _rl_lock:
        if error_429:
            _rl_state["gap"] = min(8.0, max(0.5, _rl_state["gap"] * 2))
        else:
            _rl_state["gap"] = max(0.0, _rl_state["gap"] * 0.5)

def hl_post(payload, timeout=10):
    _rl_pace()
    r = urllib.request.Request(
        HL, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    # `with` — a timeout mid-read leaves the socket ESTABLISHED and the
    # ssh-tunnel channel open; leaked channels pile up until the tunnel
    # hits EMFILE and zombies (listens but can't accept).
    kind = payload.get("type", "info")
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            out = json.load(resp)
        _api_count("hyperliquid", kind)
        _rl_feedback(False)
        return out
    except urllib.error.HTTPError as e:
        _api_count("hyperliquid", kind, error=True)
        _rl_feedback(e.code == 429)
        raise
    except Exception:
        _api_count("hyperliquid", kind, error=True)
        raise



_cache = {}
def cached(key, ttl_ms, fn):
    ent = _cache.get(key)
    if ent and now_ms() - ent[0] < ttl_ms:
        return ent[1]
    v = fn()
    _cache[key] = (now_ms(), v)
    return v


_hd_rate = [0.0]
_hd_state = {"credit": None}
_hd_lock = threading.Lock()

def _hd_key():
    k = os.environ.get("HYPEDEXER_API_KEY")
    if k:
        return k
    try:
        for ln in HD_ENV.read_text().splitlines():
            if ln.startswith("HYPEDEXER_API_KEY="):
                return ln.split("=", 1)[1].strip()
    except OSError:
        pass
    return None

def _hd_get(path_qs, timeout=15):
    """GET hypedexer REST with api-key + 1 req/s pacing."""
    k = _hd_key()
    if not k:
        return None, "no key"
    with _hd_lock:      # serialize calls — sleep inside the lock is the
        gap = 1.1 - (time.time() - _hd_rate[0])   # pacing itself; stamps
        if gap > 0:                               # fire-time so concurrent
            time.sleep(gap)                       # callers queue, not burst
        _hd_rate[0] = time.time()
    req = urllib.request.Request(HD_BASE + path_qs,
                                 headers={"X-API-Key": k})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            with _hd_lock:
                _hd_state["credit"] = r.headers.get("X-Credit-Balance")
            _api_count("hypedexer", path_qs.split("?")[0])
            return json.loads(r.read()), None
    except Exception as e:
        _api_count("hypedexer", path_qs.split("?")[0], error=True)
        return None, str(e)[:160]

# ---------- whale watchlist (REST polling, no websockets) ----------
WHALES_FILE = HOME_DATA / "whales.toml"
if not WHALES_FILE.exists():            # first run: seed defaults
    try:
        HOME_DATA.mkdir(parents=True, exist_ok=True)
        WHALES_FILE.write_bytes((RES_DIR / "whales.toml").read_bytes())
    except OSError:
        pass
WHALE_HIST = DATA / "whale_history.jsonl"
EVM_RPC = "https://rpc.hyperliquid.xyz/evm"
ARB_RPC = "https://arb1.arbitrum.io/rpc"
EVM_USDC = "0xb88339CB7199b77E23DB6E890353E22632Ba630f"
ARB_USDC = "0xaf88d065e77c8cC2239327C5EDb3A432268e5831"
TRACK_FLAGS = {"perp", "spot", "staking", "evm", "arbitrum"}
AF_ADDR = "0xfefefefefefefefefefefefefefefefefefefefe"
_hb_last = time.monotonic()           # last client request — pages poll constantly
HB_TIMEOUT = int(os.environ.get("WW_HB_TIMEOUT", "300"))                     # 5 min with zero clients = nobody's listening

_whales = {"ts_ms": 0, "poll_secs": 60, "wallets": [], "error": None,
           "events": []}
_whale_lock = threading.Lock()
_whale_hist = {}                    # addr -> [[ms, total_usd], ...] capped 1440
_whale_prev = {}                    # addr -> key balances last cycle (diff -> events)
_liq_bands = {}                     # "addr:coin" -> 0 ok / 1 warn<10% / 2 danger<5%
_whale_events = []                  # [{t, kind, text, usd}] capped 200
WHALE_EVENTS = DATA / "whale_events.jsonl"
_fill_seen = set()                  # AF fill hashes already reported
_fills_booted = False               # first cycle seeds recent buys as history

# ---------- buyback tracker ----------
# Pure AF spot-buyback history: seed file (immutable history, baked in)
# + exact fills captured live. Seed covers through BB seed_end; the app
# backfills the gap from the official API / hypurrscan once at boot.
BB_SEED = RES_DIR / "buyback_seed.json"
BB_FILLS = DATA / "buyback_fills.jsonl"
BB_GAP_STATE = DATA / "buyback_gap_state.json"
HYPE_MAX_SUPPLY = 1_000_000_000          # hard cap, verifiable constant
_bb_seed = {"meta": {}, "daily": []}
_bb_hashes = set()                       # persistent dedupe, restart-safe
_bb_lock = threading.Lock()

def _bb_load():
    """seed + existing fills into memory at boot (idempotent)."""
    global _bb_seed
    try:
        if BB_SEED.exists():
            _bb_seed = json.loads(BB_SEED.read_text())
    except Exception:
        pass
    try:
        if BB_FILLS.exists():
            legacy = False
            keys = []
            with open(BB_FILLS) as f:
                for line in f:
                    try:
                        h = json.loads(line)["h"]
                        keys.append(h)
                        if ":" not in str(h):
                            legacy = True
                    except Exception:
                        pass
            if legacy and keys:
                # pre-1.0.7 rows keyed by bare tx hash — sweep fills were
                # dropped, so this history is incomplete. seed + gap-fill
                # rebuild it correctly; set the old file aside.
                try:
                    BB_FILLS.rename(BB_FILLS.with_suffix(".jsonl.v1bak"))
                except OSError:
                    pass
            else:
                _bb_hashes.update(keys)
    except OSError:
        pass

def _fill_key(f, t=None):
    """unique per-fill key: tx hash + fill id. hash alone is the transaction —
    one sweep can fill 100+ resting orders under a single hash."""
    t = t or f.get("time") or f.get("timestamp_ms")
    h = f.get("hash", "")
    tid = f.get("tid")
    if tid is not None:
        return f"{h}:{tid}"
    if t and f.get("oid") is not None:
        return f"{t}:{f['oid']}"
    return None

def _bb_record_fills(fills):
    """persist exact AF HYPE buys — dedupe by fill hash, append-only.
    fills: raw userFills rows (already filtered or not)."""
    n = 0
    rows = []
    with _bb_lock:
        for f in fills:
            if f.get("coin") not in ("HYPE", "@107") or f.get("side") != "B":
                continue
            t = f.get("time") or f.get("timestamp_ms")
            fh = _fill_key(f, t)
            if not fh or fh in _bb_hashes:
                continue
            _bb_hashes.add(fh)
            rows.append({"t": int(t), "px": float(f["px"]),
                         "sz": float(f["sz"]), "h": fh})
        if rows:
            try:
                BB_FILLS.parent.mkdir(parents=True, exist_ok=True)
                with open(BB_FILLS, "a") as fo:
                    for r in rows:
                        fo.write(json.dumps(r, separators=(",", ":")) + "\n")
                n = len(rows)
            except OSError:
                pass
    return n

def _bb_backfill_official(start_ms, end_ms):
    """page userFillsByTime forward; official API serves only the 10k
    newest fills, so this works for gaps up to ~9 days."""
    out = []
    t = start_ms
    while t < end_ms:
        try:
            page = hl_post({"type": "userFillsByTime", "user": AF_ADDR,
                            "startTime": t, "endTime": end_ms}, timeout=20)
        except Exception:
            break
        if not page:
            break
        out.extend(page)
        last = max(f["time"] for f in page)
        if last <= t or len(page) < 2000:
            break
        t = last + 1
        time.sleep(0.3)
    return out

def _bb_backfill_hypurrscan(day0, day1, state):
    """slow polite per-day exact backfill for the deeper gap;
    writes progress so restarts resume."""
    import datetime as _dt
    day = _dt.date.fromisoformat(day0)
    end = _dt.date.fromisoformat(day1)
    while day <= end:
        d = day.isoformat()
        day += _dt.timedelta(days=1)
        if d in state.get("done", []):
            continue
        try:
            req = urllib.request.Request(
                "https://test.hypurrscan.io/address/" + AF_ADDR +
                f"/fills?start_time={d}T00:00:00Z&end_time={d}T23:59:59Z&limit=2000",
                headers={"User-Agent": "whalewatch/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                obj = json.loads(r.read())
            _api_count("hypurrscan", "fills")
            fills = obj.get("fills", [])
            got = _bb_record_fills(fills)
            state.setdefault("done", []).append(d)
            state["done"] = state["done"][-400:]
            try:
                BB_GAP_STATE.write_text(json.dumps(state))
            except OSError:
                pass
        except Exception:
            _hs_gap[0] = min(20.0, _hs_gap[0] * 1.6 + 1)
            time.sleep(30)          # 429 etc — back off, retry same day
            day = _dt.date.fromisoformat(d)
            continue
        _hs_gap[0] = max(3.2, _hs_gap[0] * 0.9)
        time.sleep(_hs_gap[0])      # hypurrscan quota is tight — adaptive

_hs_gap = [3.2]   # adaptive hypurrscan pacing, seconds

def _bb_gap_fill():
    """one-shot background: close the gap between seed end and 'now'.
    official API for short gaps, hypurrscan for the deep remainder."""
    time.sleep(8)                   # let the first whale cycle land
    try:
        seed_days = [d["d"] for d in _bb_seed.get("daily", [])]
        if not seed_days:
            return
        import datetime as _dt
        seed_end = _dt.date.fromisoformat(seed_days[-1])
        today = _dt.datetime.utcnow().date()
        gap0 = seed_end + _dt.timedelta(days=1)
        if gap0 >= today:
            return                  # seed current — nothing to do
        state = {}
        try:
            state = json.loads(BB_GAP_STATE.read_text())
        except Exception:
            pass
        # exact recent window first: official 10k-fill reach (~9 days)
        since = now_ms() - 9 * 86_400_000
        fills = _bb_backfill_official(since, now_ms())
        if fills:
            _bb_record_fills(fills)
        # deeper remainder, if any, via hypurrscan (slow, resumable)
        cutoff = today - _dt.timedelta(days=9)
        if gap0 < cutoff:
            _bb_backfill_hypurrscan(
                gap0.isoformat(), (cutoff - _dt.timedelta(days=1)).isoformat(), state)
    except Exception:
        pass

def _bb_series():
    """merged daily series: seed buckets + exact fills aggregated per day."""
    import datetime as _dt
    daily = {}
    for row in _bb_seed.get("daily", []):
        daily[row["d"]] = [row["hype"], row["usd"], 0]   # hype, usd, fills
    seed_days = [d["d"] for d in _bb_seed.get("daily", [])]
    seed_end = seed_days[-1] if seed_days else ""
    try:
        with open(BB_FILLS) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                d = _dt.datetime.utcfromtimestamp(r["t"] / 1000).date().isoformat()
                if d <= seed_end:
                    continue          # seed owns history — exact wins after
                b = daily.setdefault(d, [0.0, 0.0, 0])
                b[0] += r["sz"]
                b[1] += r["sz"] * r["px"]
                b[2] += 1
    except OSError:
        pass
    out = [{"d": d, "hype": round(v[0], 2), "usd": round(v[1], 2), "fills": v[2]}
           for d, v in sorted(daily.items()) if v[0] > 0 or v[1] > 0]
    return out, seed_end

def _bb_rolling24():
    """exact rolling-24h totals from live fills — independent of UTC
    midnight, unlike the 'today' card."""
    cut = now_ms() - 86_400_000
    usd = hype = 0.0
    try:
        with open(BB_FILLS) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if r["t"] >= cut:
                    usd += r["sz"] * r["px"]
                    hype += r["sz"]
    except OSError:
        pass
    return round(usd, 2), round(hype, 2)


def api_buybacks():
    series, seed_end = _bb_series()
    tot_hype = sum(r["hype"] for r in series)
    tot_usd = sum(r["usd"] for r in series)
    import datetime as _dt
    today_d = _dt.datetime.utcnow().date().isoformat()
    today = series[-1] if series and series[-1]["d"] == today_d else None
    by_day = {r["d"]: r["usd"] for r in series}
    d0 = _dt.datetime.utcnow().date()
    avg30 = sum(by_day.get((d0 - _dt.timedelta(days=i)).isoformat(), 0.0)
                for i in range(30)) / 30
    u24, h24 = _bb_rolling24()
    return {"daily": series,
            "stats": {
                "usd_24h": u24, "hype_24h": h24,
                "total_hype": round(tot_hype, 2),
                "total_usd": round(tot_usd, 2),
                "avg_cost": round(tot_usd / tot_hype, 2) if tot_hype else 0,
                "today_usd": today["usd"] if today else 0,
                "today_hype": today["hype"] if today else 0,
                "avg30_usd": round(avg30, 2),
                "pct_supply": round(tot_hype / HYPE_MAX_SUPPLY * 100, 3),
                "seed_end": seed_end,
                "exact_through": _bb_seed.get("meta", {}).get("exact_through", ""),
                "method": _bb_seed.get("meta", {}).get("method", ""),
            }, "ts_ms": now_ms()}

_bb_load()
threading.Thread(target=_bb_gap_fill, daemon=True).start()

# ---------- optional Gumroad license gate ----------
# OFF unless a product id is baked in (paid build) or set via env for
# testing — the free release ships with this empty and never gates.
GUMROAD_PRODUCT = os.environ.get("WHALEWATCH_GUMROAD_PRODUCT", "")
LICENSE_FILE = DATA / "license.json"


def _license_required():
    return bool(GUMROAD_PRODUCT)


def _licensed():
    try:
        return json.loads(LICENSE_FILE.read_text()).get("ok") is True
    except Exception:
        return False


def _license_verify(key):
    """POST the key to Gumroad; cache the grant so later runs (and
    offline starts) don't re-verify."""
    data = urllib.parse.urlencode({
        "product_id": GUMROAD_PRODUCT,
        "license_key": key.strip(),
        "increment_uses_count": "false"}).encode()
    req = urllib.request.Request(
        "https://api.gumroad.com/v2/licenses/verify", data=data)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            resp = json.load(r)
    except Exception as e:
        return {"error": f"verify failed: {str(e)[:120]}"}, 502
    if not resp.get("success"):
        return {"error": resp.get("message") or "key not recognised"}, 403
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        LICENSE_FILE.write_text(json.dumps({
            "ok": True, "key": key.strip(),
            "email": (resp.get("purchase") or {}).get("email"),
            "ts_ms": now_ms()}))
    except OSError:
        pass
    return {"ok": True}, 200


def _whale_emit(kind, text, usd=None, t=None, who=None):
    ev = {"t": t or now_ms(), "kind": kind, "text": text, "usd": usd}
    if who:
        ev["who"] = who
    _whale_events.append(ev)
    del _whale_events[:-200]
    try:
        with open(WHALE_EVENTS, "a") as f:
            f.write(json.dumps(ev) + "\n")
    except OSError:
        pass


def _whale_events_load():
    if not WHALE_EVENTS.exists():
        return
    try:
        for ln in WHALE_EVENTS.read_text().splitlines()[-200:]:
            _whale_events.append(json.loads(ln))
    except Exception:
        pass


def _trim_log(path, keep):
    """Bound the append-only jsonl files — only the tail is ever read,
    so once past ~2MB rewrite with just the kept lines instead of
    growing forever."""
    try:
        if path.stat().st_size < 2_000_000:
            return
        lines = path.read_text().splitlines()[-keep:]
        tmp = path.with_suffix(".tmp")
        tmp.write_text("\n".join(lines) + "\n")
        tmp.replace(path)
    except OSError:
        pass


def load_whales():
    try:
        with open(WHALES_FILE, "rb") as f:
            cfg = tomllib.load(f)
    except Exception:
        return {"poll_secs": 60, "wallet": []}
    cfg.setdefault("wallet", [])
    return cfg


def save_whales(cfg):
    lines = [f'poll_secs = {int(cfg.get("poll_secs", 60))}', ""]
    for w in cfg["wallet"]:
        trk = ", ".join(f'"{t}"' for t in w["track"])
        san = lambda v: re.sub(r'[\r\n\\"]', "", str(v))
        lines += ["[[wallet]]",
                  f'address = "{san(w["address"])}"',
                  f'label = "{san(w["label"])}"',
                  f'group = "{san(w["group"])}"',
                  f'track = [{trk}]', ""]
    tmp = WHALES_FILE.with_suffix(".tmp")
    tmp.write_text("\n".join(lines))
    tmp.replace(WHALES_FILE)


def _rpc_batch(url, calls, timeout=15):
    """One HTTP request carrying N JSON-RPC calls -> {id: result}."""
    payload = [{"jsonrpc": "2.0", "method": m, "params": p, "id": i}
               for i, (m, p) in enumerate(calls)]
    r = urllib.request.Request(url, data=json.dumps(payload).encode(),
                               headers={"Content-Type": "application/json",
                                        "User-Agent": "hl-dash/1.0"})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            out = {x["id"]: x.get("result") for x in json.load(resp)}
        _api_count("evm" if "hyperliquid" in url else "arbitrum", "rpc_batch")
        return out
    except Exception:
        _api_count("evm" if "hyperliquid" in url else "arbitrum",
                   "rpc_batch", error=True)
        raise


def _bal_of(addr):
    return "0x70a08231" + addr[2:].lower().rjust(64, "0")


def _whale_poll_wallet(w, mids):
    addr = w["address"].lower()
    row = {"address": addr, "label": w["label"], "group": w["group"],
           "track": w["track"], "error": None}
    try:
        wd2 = None
        if "perp" in w["track"] and "spot" in w["track"]:
            # one combined call instead of two — halves per-wallet cost
            wd2 = hl_post({"type": "webData2", "user": addr})
        if "perp" in w["track"]:
            ch = wd2["clearinghouseState"] if wd2 else \
                hl_post({"type": "clearinghouseState", "user": addr})
            ms = ch["marginSummary"]
            row["perp"] = {"equity": float(ms["accountValue"]),
                           "margin_used": float(ms["totalMarginUsed"]),
                           "positions": [], "upnl": 0.0}
            for p in ch["assetPositions"]:
                pos = p["position"]
                lev = pos.get("leverage") or {}
                szi, liq = float(pos["szi"]), None
                if pos.get("liquidationPx"):
                    liq = float(pos["liquidationPx"])
                mk = mids.get(pos["coin"])
                dist = None
                if liq and mk:
                    # % for mark to travel until liq — always positive
                    dist = (abs(mk - liq) / mk) * 100
                row["perp"]["positions"].append({
                    "coin": pos["coin"],
                    "side": "LONG" if szi > 0 else "SHORT",
                    "sz": abs(szi),
                    "entry": float(pos["entryPx"]),
                    "upnl": float(pos["unrealizedPnl"]),
                    "lev": lev.get("value"),
                    "liq": liq, "liq_dist_pct": dist})
                row["perp"]["upnl"] += float(pos["unrealizedPnl"])
                if dist is not None:
                    band = 2 if dist < 5 else 1 if dist < 10 else 0
                    bk = f"{addr}:{pos['coin']}"
                    if bk in _liq_bands and band > _liq_bands.get(bk, 0):
                        ntl = abs(szi) * (mk or 0)
                        _whale_emit("liqrisk",
                                    f"{w['label']} {pos['coin']} "
                                    f"{'LONG' if szi > 0 else 'SHORT'} "
                                    f"{dist:.1f}% from liq "
                                    f"(${ntl:,.0f})", ntl)
                    _liq_bands[bk] = band
                else:
                    _liq_bands.pop(f"{addr}:{pos['coin']}", None)
        if "spot" in w["track"]:
            sp = ({"balances": wd2["spotState"]["balances"]} if wd2 else
                  hl_post({"type": "spotClearinghouseState", "user": addr}))
            bals = []
            for b in sp["balances"]:
                tot = float(b["total"])
                if tot <= 0:
                    continue
                px = (1.0 if b["coin"] == "USDC" else
                      mids.get(f"#{b.get('token')}") or
                      mids.get(b["coin"]))
                bals.append({"coin": b["coin"], "total": tot,
                             "usd": tot * px if px else None})
            bals.sort(key=lambda b: -(b["usd"] or 0))
            row["spot"] = bals[:12]
        if "staking" in w["track"]:
            d = hl_post({"type": "delegatorSummary", "user": addr})
            row["staking"] = {
                "delegated": float(d.get("delegated") or 0),
                "undelegated": float(d.get("undelegated") or 0),
                "pending_wd": float(d.get("totalPendingWithdrawal") or 0)}
    except Exception as e:
        row["error"] = str(e)[:120]
    return row


def _whale_total(r, mids):
    t = 0.0
    if r.get("perp"):
        t += r["perp"]["equity"]
    for b in r.get("spot", []):
        t += b["usd"] or 0
    if r.get("staking"):
        t += (r["staking"]["delegated"] + r["staking"]["undelegated"]) \
            * mids.get("HYPE", 0)
    if r.get("evm") and not r["evm"].get("error"):
        t += r["evm"].get("usdc", 0) + r["evm"].get("hype", 0) * mids.get("HYPE", 0)
    if r.get("arbitrum") and not r["arbitrum"].get("error"):
        t += r["arbitrum"].get("usdc", 0)
    return t


def _whale_mids():
    """Coin -> USD price. allMids covers perp coins; spot tokens are
    priced under "#<token index>" from their USDC pair — names collide
    (anyone can deploy a "BRIDGE") so the balance's token field is the
    only safe key. Name keys stay for perp coins and HYPE lookups."""
    out = {"USDC": 1.0, "USDH": 1.0}
    try:
        out.update({k: float(v) for k, v in
                    hl_post({"type": "allMids"}).items()})
    except Exception:
        pass
    try:
        meta, ctxs = hl_post({"type": "spotMetaAndAssetCtxs"})
        for u in meta["universe"]:
            pair = u.get("tokens") or []
            i = u.get("index")      # ctxs is indexed by universe index,
            if len(pair) != 2 or pair[1] != 0 or \
                    not isinstance(i, int) or i >= len(ctxs):
                continue            # only USDC-quoted pairs price USD
            out[f"#{pair[0]}"] = float(ctxs[i]["markPx"])
    except Exception:
        pass
    return out


def _whale_enrich_chains(rows, wallets):
    """EVM/Arbitrum balances for the given rows — ONE batched RPC call per
    chain regardless of wallet count (works for a single wallet too)."""
    evm_adds = [w["address"].lower() for w in wallets if "evm" in w["track"]]
    if evm_adds:
        try:
            calls = []
            for a in evm_adds:
                calls.append(("eth_getBalance", [a, "latest"]))
                calls.append(("eth_call", [{"to": EVM_USDC,
                                            "data": _bal_of(a)}, "latest"]))
            res = _rpc_batch(EVM_RPC, calls)
            by = {a: {"hype": int(res.get(i * 2) or "0x0", 16) / 1e18,
                      "usdc": int(res.get(i * 2 + 1) or "0x0", 16) / 1e6}
                  for i, a in enumerate(evm_adds)}
            for r in rows:
                if r["address"] in by:
                    r["evm"] = by[r["address"]]
        except Exception as e:
            for r in rows:
                if "evm" in r["track"]:
                    r["evm"] = {"error": str(e)[:100]}
    arb_adds = [w["address"].lower() for w in wallets if "arbitrum" in w["track"]]
    if arb_adds:
        try:
            calls = [("eth_call", [{"to": ARB_USDC, "data": _bal_of(a)},
                                   "latest"]) for a in arb_adds]
            res = _rpc_batch(ARB_RPC, calls)
            for i, a in enumerate(arb_adds):
                for r in rows:
                    if r["address"] == a:
                        r["arbitrum"] = {"usdc": int(res.get(i) or "0x0", 16) / 1e6}
        except Exception as e:
            for r in rows:
                if "arbitrum" in r["track"]:
                    r["arbitrum"] = {"error": str(e)[:100]}


def _whale_row_errored(r):
    """True when any tracked source reported an error — the row's
    balances are incomplete, so a $0 total is a failed poll, not a
    real balance."""
    if r.get("error"):
        return True
    for k in ("evm", "arbitrum"):
        v = r.get(k)
        if isinstance(v, dict) and v.get("error"):
            return True
    return False


def _whale_finalize_row(r, mids, now):
    """total + pipeline-event diff + history point for one row."""
    r["total_usd"] = _whale_total(r, mids)
    # errored all-zero row = failed poll: keep it out of history, prev
    # and the event diff (a 0-vs-real diff would emit false moves)
    if r["total_usd"] == 0 and _whale_row_errored(r):
        return
    # --- pipeline event detection (diff vs previous cycle) ---
    prev = _whale_prev.get(r["address"], {})
    cur = {"total": r["total_usd"],
           "spot_usdc": next((b["total"] for b in r.get("spot", [])
                              if b["coin"] == "USDC"), 0),
           "spot_hype": next((b["total"] for b in r.get("spot", [])
                              if b["coin"] == "HYPE"), 0),
           "evm_usdc": (r.get("evm") or {}).get("usdc", 0)
                       if isinstance(r.get("evm"), dict)
                       and not r["evm"].get("error") else 0,
           "arb_usdc": (r.get("arbitrum") or {}).get("usdc", 0)
                       if isinstance(r.get("arbitrum"), dict)
                       and not r["arbitrum"].get("error") else 0}
    if prev:
        if r["address"] == AF_ADDR:
            du, dh = cur["spot_usdc"] - prev["spot_usdc"], \
                     cur["spot_hype"] - prev["spot_hype"]
            if du > 25_000:
                _whale_emit("yield", f"AF USDC +${du:,.0f} — AQA payment",
                            du)
            if dh > 500:
                _whale_emit("buy", f"AF HYPE +{dh:,.0f} — buyback stack",
                            dh * mids.get("HYPE", 0))
        for key, tag in (("evm_usdc", "EVM USDC"),
                         ("arb_usdc", "Arb USDC")):
            if cur[key] > 1e6 and prev.get(key):
                dd = cur[key] - prev[key]
                if abs(dd) > 5e6:
                    _whale_emit("move",
                                f"{r['label']} {tag} "
                                f"{'+' if dd > 0 else '−'}${abs(dd)/1e6:.2f}M",
                                dd)
    _whale_prev[r["address"]] = cur
    h = _whale_hist.setdefault(r["address"], [])
    h.append([now, r["total_usd"]])
    if len(h) > 1440:
        del h[:len(h) - 1440]
    r["hist"] = h[-240:]
    if len(h) >= 2:
        r["d_poll"] = h[-1][1] - h[-2][1]
    old = [x for x in h if x[0] < now - 86_400_000]
    if old:
        r["d_24h"] = h[-1][1] - old[-1][1]


def _whale_cycle():
    cfg = load_whales()
    wallets = cfg["wallet"]
    mids = _whale_mids()
    rows = [_whale_poll_wallet(w, mids) for w in wallets]
    _whale_enrich_chains(rows, wallets)
    now = now_ms()
    # whole-cycle outage: every wallet polled to exactly $0 — in
    # practice a network/HL outage (seen 2026-11-10 15:13 UTC, DNS
    # failure). Keep the previous rows and flag the error instead of
    # recording a fleet-wide zero and emitting false pipeline events.
    if rows and all(_whale_total(r, mids) == 0 for r in rows):
        with _whale_lock:
            _whales["error"] = ("poll outage — all wallets returned 0, "
                                "kept previous values")
        return
    for r in rows:
        _whale_finalize_row(r, mids, now)
    # AF fills -> HYPE buy events (1 extra info call per cycle)
    global _fills_booted
    if any(w["address"].lower() == AF_ADDR for w in wallets):
        try:
            fills = hl_post({"type": "userFills", "user": AF_ADDR})
            if not _fills_booted and not _fill_seen:
                # restart-safe: never alert for fills already persisted
                with _bb_lock:
                    _fill_seen.update(_bb_hashes)
            _bb_record_fills(fills)
            fresh = sorted(fills, key=lambda f: f["time"])
            if len(_fill_seen) > 5000:
                _fill_seen.clear()
            buys = [f for f in fresh
                    if f.get("coin") in ("HYPE", "@107")
                    and f.get("side") == "B"]
            new = []
            for f in buys:
                fh = _fill_key(f)
                if not fh or fh in _fill_seen:
                    continue
                _fill_seen.add(fh)
                new.append(f)
            if new:
                if not _fills_booted and len(new) > 20:
                    new = new[-20:]     # boot: seed only the recent slice
                sz = sum(float(f["sz"]) for f in new)
                usd = sum(float(f["sz"]) * float(f["px"]) for f in new)
                _whale_emit("fill",
                            f"AF bought {sz:,.1f} HYPE ≈ ${usd:,.0f} "
                            f"({len(new)} fills)",
                            usd)
            _fills_booted = True
        except Exception as e:
            _whale_emit("err", f"af fills: {str(e)[:80]}")
    try:
        WHALE_HIST.parent.mkdir(parents=True, exist_ok=True)
        with open(WHALE_HIST, "a") as f:
            f.write(json.dumps({"t": now, "w": {
                r["address"]: round(r["total_usd"], 2) for r in rows
                if not (r.get("total_usd") == 0 and
                        _whale_row_errored(r))}}) + "\n")
    except OSError:
        pass
    _trim_log(WHALE_HIST, 1440)     # caps match what the loaders read
    _trim_log(WHALE_EVENTS, 5000)   # (events kept deeper for 7d stats)
    with _whale_lock:
        _whales.update(ts_ms=now, wallets=rows,
                       poll_secs=int(cfg.get("poll_secs", 60)), error=None,
                       events=list(_whale_events[-60:]),
                       pipeline=_pipeline_stats())


def _whale_poll_now(w):
    """Immediate single-wallet poll after an add/update — same
    poll+enrichment+finalize path as the cycle, upserted into
    _whales['wallets'] under the lock in config order. Runs on a
    daemon thread; the regular cadence is untouched."""
    try:
        mids = _whale_mids()
        row = _whale_poll_wallet(w, mids)
        _whale_enrich_chains([row], [w])
        _whale_finalize_row(row, mids, now_ms())
        with _whale_lock:
            ws = _whales["wallets"]
            for i, old in enumerate(ws):
                if old["address"] == row["address"]:
                    ws[i] = row
                    break
            else:
                order = {x["address"].lower(): j
                         for j, x in enumerate(load_whales()["wallet"])}
                ws.append(row)
                ws.sort(key=lambda r: order.get(r["address"], 999))
            _whales["ts_ms"] = now_ms()
            _whales["events"] = list(_whale_events[-60:])
    except Exception as e:
        with _whale_lock:
            _whales["error"] = str(e)[:200]


def _pipeline_stats():
    """AF payout/buyback aggregates from the persisted event file —
    payouts (≥$1M inflow or yield) get the ledger record (names the
    sender) when both fired for the same payment."""
    out = {"yield_24h": 0.0, "yield_7d": 0.0,
           "bought_24h": 0.0, "bought_7d": 0.0,
           "last_payout": None, "payouts": []}
    try:
        evs = [json.loads(ln)
               for ln in WHALE_EVENTS.read_text().splitlines()]
    except Exception:
        evs = list(_whale_events)
    now = now_ms()
    cand = []
    for e in evs:
        k, usd, t = e.get("kind"), e.get("usd") or 0, e.get("t", 0)
        if k == "yield":
            if t > now - 86_400_000:
                out["yield_24h"] += usd
            if t > now - 7 * 86_400_000:
                out["yield_7d"] += usd
            if usd >= 1e6:
                cand.append(e)
        elif k == "fill":
            if t > now - 86_400_000:
                out["bought_24h"] += usd
            if t > now - 7 * 86_400_000:
                out["bought_7d"] += usd
        elif k == "ledger" and usd >= 1e6 \
                and " inflow " in e.get("text", ""):
            cand.append(e)
    cand.sort(key=lambda e: e["t"])
    pays = []
    for e in cand:
        if pays and abs(e["t"] - pays[-1]["t"]) < 120_000:
            if e.get("who") and not pays[-1].get("who"):
                pays[-1] = e          # ledger names the sender
            continue
        pays.append(e)
    out["payouts"] = pays[-8:]
    out["last_payout"] = pays[-1] if pays else None
    return out


def _whale_hist_load():
    if not WHALE_HIST.exists():
        return
    try:
        for ln in WHALE_HIST.read_text().splitlines()[-1440:]:
            rec = json.loads(ln)
            w = rec.get("w") or {}
            if w and all(v == 0 for v in w.values()):
                continue        # persisted outage record — drop in memory
            for a, v in w.items():
                _whale_hist.setdefault(a, []).append([rec["t"], v])
    except Exception:
        pass


def _whale_seed_skeleton():
    """instant skeleton rows from config so the table is populated the
    moment the page loads — real data replaces them on the first poll."""
    try:
        cfg = load_whales()
        rows = [{"address": w["address"].lower(), "label": w["label"],
                 "group": w["group"], "track": w["track"], "error": None,
                 "pending": True, "hist": [], "total_usd": None}
                for w in cfg["wallet"]]
        with _whale_lock:
            if not _whales["wallets"]:
                _whales["wallets"] = rows
                _whales["ts_ms"] = now_ms()
                _whales["poll_secs"] = int(cfg.get("poll_secs", 60))
    except Exception:
        pass


def _whale_loop():
    _whale_seed_skeleton()
    time.sleep(7)                       # let report/bots bursts settle first
    while True:
        try:
            _whale_cycle()
        except Exception as e:
            with _whale_lock:
                _whales["error"] = str(e)[:200]
        try:
            secs = int(load_whales().get("poll_secs", 60))
        except Exception:
            secs = 60
        time.sleep(max(15, secs))


def api_whales():
    with _whale_lock:
        return dict(_whales, wallets=list(_whales["wallets"]))


def api_whale_history(addr):
    """full persisted equity series for one wallet — the jsonl goes
    well beyond the in-memory 1440-point cap."""
    addr = (addr or "").lower()
    pts = []
    try:
        with open(WHALE_HIST) as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                w = rec.get("w") or {}
                if addr in w and w[addr] is not None:
                    pts.append([rec["t"], w[addr]])
    except OSError:
        pass
    if len(pts) < 2:                        # fall back to memory
        pts = list(_whale_hist.get(addr, []))
    return {"address": addr, "points": pts[-3000:], "ts_ms": now_ms()}


def api_whales_update(body):
    """POST add/update/delete on the watchlist file."""
    act = body.get("action")
    addr = (body.get("address") or "").strip()
    cfg = load_whales()
    if act == "delete":
        cfg["wallet"] = [w for w in cfg["wallet"]
                         if w["address"].lower() != addr.lower()]
        save_whales(cfg)
        with _whale_lock:
            _whales["wallets"] = [r for r in _whales["wallets"]
                                  if r["address"] != addr.lower()]
        return {"ok": True}, 200
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", addr):
        return {"error": "invalid 0x address"}, 400
    label = (body.get("label") or "").strip()[:40]
    group = (body.get("group") or "whales").strip()[:24] or "whales"
    track = [t for t in body.get("track", []) if t in TRACK_FLAGS]
    if not label:
        return {"error": "label required"}, 400
    if not track:
        return {"error": "pick at least one track flag"}, 400
    addr_l = addr.lower()
    target = None
    if act == "add":
        if any(w["address"].lower() == addr_l for w in cfg["wallet"]):
            return {"error": "address already tracked"}, 409
        target = {"address": addr, "label": label,
                  "group": group, "track": track}
        cfg["wallet"].append(target)
    elif act == "update":
        hit = [w for w in cfg["wallet"] if w["address"].lower() == addr_l]
        if not hit:
            return {"error": "not found"}, 404
        hit[0].update(label=label, group=group, track=track)
        target = hit[0]
    else:
        return {"error": "unknown action"}, 400
    save_whales(cfg)
    threading.Thread(target=_whale_poll_now, args=(target,),
                     daemon=True).start()
    return {"ok": True}, 200


def api_whale_profile(addr):
    """On-demand hypedexer completed-trades summary for any wallet —
    one call per click, cached 10min."""
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", addr or ""):
        return {"error": "bad address"}, 400
    def go():
        obj, err = _hd_get(
            f"/completed-trades/summary?user={addr}&coin=HYPE")
        if err:
            return {"error": err}
        d = (obj or {}).get("data") or {}
        return {"summary": d, "ts_ms": now_ms()}
    return cached(f"hd_wp:{addr.lower()}", 600_000, go)




# ---------- asset charts (candles) ----------
def api_assets():
    """tradable asset list for the chart picker — perp names + spot
    pairs, cached 10min. Free, keyless, official API."""
    def go():
        out = []
        # main crypto perp dex (empty dex param = default)
        meta = hl_post({"type": "meta"})
        for u in meta.get("universe", []):
            n = u.get("name")
            if n:
                out.append({"coin": n, "kind": "crypto"})
        # HIP-3 deployer dexes: stocks, commodities, forex, indexes,
        # pre-IPO — names arrive pre-prefixed ("xyz:TSLA").
        # parallel with per-dex fault tolerance: one dead dex (or a
        # slow network) must never cost the whole list.
        try:
            dexes = [d.get("name") for d in hl_post({"type": "perpDexs"})
                     if isinstance(d, dict) and d.get("name")]
        except Exception:
            dexes = []
        def scan(dex):
            try:
                m = hl_post({"type": "meta", "dex": dex}, timeout=8)
                return [(u["name"], dex) for u in m.get("universe", [])
                        if u.get("name")]
            except Exception:
                return []
        if dexes:
            results = {}
            def scan_into(dex):
                results[dex] = scan(dex)
            ts = [threading.Thread(target=scan_into, args=(dex,), daemon=True)
                  for dex in dexes]
            for t in ts: t.start()
            for t in ts: t.join(12)
            for dex in dexes:
                for n, k in results.get(dex, []):
                    out.append({"coin": n, "kind": k})
        try:
            smeta, _ = hl_post({"type": "spotMetaAndAssetCtxs"})
            for u in smeta.get("universe", []):
                n = u.get("name")
                if n:
                    out.append({"coin": n, "kind": "spot"})
        except Exception:
            pass
        return {"assets": out}
    key = "assets"
    ent = _cache.get(key)
    if ent and now_ms() - ent[0] < 3_600_000:
        return ent[1]
    try:                                # warm start: disk cache first
        if key not in _cache:
            disk = json.loads((DATA / "assets_cache.json").read_text())
            if disk.get("assets") and now_ms() - disk.get("ts", 0) < 86_400_000:
                _cache[key] = (now_ms() - 3_000_000, {"assets": disk["assets"]})
                return _cache[key][1]   # serve stale-while-revalidate
    except Exception:
        pass
    v = go()
    _cache[key] = (now_ms(), v)
    if v.get("assets"):
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            (DATA / "assets_cache.json").write_text(
                json.dumps({"ts": now_ms(), "assets": v["assets"]}))
        except OSError:
            pass
    return v


_CANDLE_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000,
              "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}

def api_candles(coin, interval, hours):
    """candleSnapshot proxy — bounds: <=5000 candles per call, cache
    short for fast intervals, long for daily."""
    try:
        ent = _cache.get("assets")           # non-blocking: validate only
        if ent:                              # when the list is already warm —
            known = {a["coin"] for a in ent[1]["assets"]}
            if known and coin not in known:
                return {"error": "unknown coin"}, 400
    except Exception:
        pass                        # list offline — let upstream decide
    if interval not in _CANDLE_MS:
        return {"error": "bad interval"}, 400
    hours = max(1, min(int(hours), 24 * 365))
    step = _CANDLE_MS[interval]
    hours = min(hours, step * 5000 // 3_600_000)     # API cap: 5000 rows
    end = now_ms()
    start = end - hours * 3_600_000
    ttl = min(max(step // 2, 15_000), 300_000)
    key = f"candles:{coin}:{interval}:{hours}"
    def go():
        d = hl_post({"type": "candleSnapshot",
                     "req": {"coin": coin, "interval": interval,
                             "startTime": start, "endTime": end}},
                    timeout=20)
        if not isinstance(d, list):
            return {"error": "no data"}
        return {"coin": coin, "interval": interval,
                "candles": [{"t": c["t"], "o": float(c["o"]),
                             "h": float(c["h"]), "l": float(c["l"]),
                             "c": float(c["c"]), "v": float(c["v"]),
                             "n": c["n"]} for c in d],
                "ts_ms": now_ms()}
    try:
        return cached(key, ttl, go), 200
    except Exception as e:
        return {"error": str(e)[:120]}, 502


def api_settings_update(body):
    """user-facing controls — currently just the poll cadence.
    writes whales.toml so it survives restarts."""
    secs = body.get("poll_secs")
    allowed = (60, 300, 600, 900, 1800, 3600, 21600, 43200, 86400)
    if secs is not None:
        if int(secs) not in allowed:
            return {"error": "pick a listed interval"}, 400
        cfg = load_whales()
        cfg["poll_secs"] = int(secs)
        save_whales(cfg)
        with _whale_lock:
            _whales["poll_secs"] = int(secs)
    return {"ok": True, "poll_secs": int(load_whales().get("poll_secs", 60))}, 200


def api_state():
    """Minimal market strip for the top bar — HYPE mid from allMids."""
    def go():
        mids = hl_post({"type": "allMids"})
        return {"price": {"mid": float(mids["HYPE"])},
                "ts_ms": now_ms()}
    try:
        return cached("state", 10_000, go)
    except Exception as e:
        return {"error": str(e)[:120]}


def api_shutdown():
    """Clean exit — the UI's quit button. os._exit so it dies in both
    serve_forever and webview modes (and takes the PyInstaller parent
    down with it). Delay lets the response flush first."""
    def go():
        time.sleep(0.4)
        os._exit(0)
    threading.Thread(target=go, daemon=True).start()
    return {"ok": True}


_MIME = {".html": "text/html; charset=utf-8", ".css": "text/css",
         ".js": "application/javascript; charset=utf-8",
         ".png": "image/png", ".svg": "image/svg+xml"}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        # the webkit webview disk-caches aggressively and nothing ever
        # invalidates it — after an upgrade it can run a stale copy of a
        # page against the new backend. everything here is localhost and
        # tiny; correctness beats caching.
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj).encode(), "application/json")

    def _file(self, p):
        try:
            self._send(200, p.read_bytes(),
                       _MIME.get(p.suffix, "application/octet-stream"))
        except FileNotFoundError:
            self._send(404, b"not found", "text/plain")

    def do_GET(self):
        global _hb_last
        _hb_last = time.monotonic()
        u = urlparse(self.path)
        p = u.path
        try:
            if p in ("/", "/index.html", "/whales"):
                return self._file(STATIC / "index.html")
            if p in ("/buybacks", "/buybacks.html"):
                return self._file(STATIC / "buybacks.html")
            if p == "/favicon.ico":
                return self._file(STATIC / "favicon.svg")
            if p.startswith("/api/") and _license_required() \
                    and not _licensed() and p != "/api/license":
                return self._json(
                    {"error": "license required", "license_required": True},
                    402)
            if p == "/api/license":
                return self._json({"required": _license_required(),
                                   "licensed": _licensed()})
            if p.startswith("/static/"):
                name = Path(p).name
                return self._file(STATIC / name)
            if p == "/api/whales":
                return self._json(api_whales())
            if p == "/api/whale_history":
                addr = parse_qs(u.query).get("addr", [""])[0]
                return self._json(api_whale_history(addr))
            if p == "/api/whale_profile":
                addr = parse_qs(u.query).get("addr", [""])[0]
                return self._json(api_whale_profile(addr))
            if p == "/api/buybacks":
                return self._json(api_buybacks())
            if p == "/api/apistats":
                return self._json(api_apistats())
            if p == "/api/assets":
                try:
                    return self._json(api_assets())
                except Exception as e:
                    return self._json({"error": str(e)[:120]}, 502)
            if p == "/api/candles":
                q = parse_qs(u.query)
                obj, code = api_candles(
                    q.get("coin", ["HYPE"])[0],
                    q.get("interval", ["1h"])[0],
                    q.get("hours", ["168"])[0])
                return self._json(obj, code)
            if p in ("/charts", "/charts.html"):
                return self._file(STATIC / "charts.html")
            if p in ("/settings", "/settings.html"):
                return self._file(STATIC / "settings.html")
            if p in ("/help", "/help.html"):
                return self._file(STATIC / "help.html")
            if p in ("/chat", "/chat.html"):
                return self._file(STATIC / "chat.html")
            if p in ("/api/backup",):
                try:
                    with open(WHALES_FILE) as f:
                        t = f.read()
                except OSError:
                    t = ""
                return self._json({"version": VERSION, "whales_toml": t,
                                   "ts_ms": now_ms()})
            if p == "/api/state":
                return self._json(api_state())
            if p == "/api/ping":
                # cheap liveness probe for the single-instance check —
                # only OUR server answers this exact shape
                return self._json({"app": "whalewatch", "ts_ms": now_ms()})
            # shell stubs — the shared top bar polls these; a standalone
            # has no fleet, so answer with empty-but-valid payloads
            if p == "/api/bots":
                return self._json({"bots": [], "up_health": {}})
            if p == "/api/gateway":
                return self._json({"gateways": []})
            if p == "/api/acct_health":
                return self._json({})
            self._send(404, b"not found", "text/plain")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            try:
                self._json({"error": str(e)}, 502)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def do_POST(self):
        global _hb_last
        _hb_last = time.monotonic()
        u = urlparse(self.path)
        host = self.headers.get("Host", "")
        if not re.match(r"^(127\.0\.0\.1|localhost)(:\d+)?$", host):
            return self._send(403, b"forbidden", "text/plain")
        origin = self.headers.get("Origin")
        if origin and not re.match(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", origin):
            return self._send(403, b"forbidden", "text/plain")
        try:
            n = min(int(self.headers.get("Content-Length", 0)), 1 << 20)
            body = json.loads(self.rfile.read(n) or b"{}")
            if u.path == "/api/license":
                key = (body.get("key") or "").strip()
                if not _license_required():
                    return self._json({"ok": True})
                if not key:
                    return self._json({"error": "key required"}, 400)
                obj, code = _license_verify(key)
                return self._json(obj, code)
            if _license_required() and not _licensed():
                return self._json(
                    {"error": "license required", "license_required": True},
                    402)
            if u.path == "/api/whales":
                obj, code = api_whales_update(body)
                return self._json(obj, code)
            if u.path == "/api/shutdown":
                return self._json(api_shutdown())
            if u.path == "/api/save_csv":
                # downloads don't work inside the embedded webkit window —
                # write straight to ~/Downloads instead (both modes)
                try:
                    fn = re.sub(r"[^A-Za-z0-9_.-]", "_", body.get("filename") or "whalewatch.csv")
                    data = str(body.get("content") or "")
                    dl = os.path.expanduser("~/Downloads")
                    os.makedirs(dl, exist_ok=True)
                    path = os.path.join(dl, fn)
                    with open(path, "w") as f:
                        f.write(data)
                    return self._json({"ok": True, "path": path})
                except Exception as e:
                    return self._json({"error": str(e)[:200]}, 500)
            if u.path == "/api/restore":
                try:
                    toml_txt = str(body.get("whales_toml") or "")
                    if "[[wallet]]" in toml_txt or "poll_secs" in toml_txt:
                        cfg = tomllib.loads(toml_txt)      # validate first
                        for w in cfg.get("wallet", []):
                            assert w.get("address", "").startswith("0x")
                        with open(WHALES_FILE, "w") as f:
                            f.write(toml_txt)
                        threading.Thread(target=_whale_cycle, daemon=True).start()
                    return self._json({"ok": True})
                except Exception as e:
                    return self._json({"error": str(e)[:200]}, 400)
            if u.path == "/api/settings":
                obj, code = api_settings_update(body)
                return self._json(obj, code)
            self._send(404, b"not found", "text/plain")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            try:
                self._json({"error": str(e)}, 502)
            except (BrokenPipeError, ConnectionResetError):
                pass


def _open_external(uri):
    """hand a URL to the system browser, any platform."""
    import subprocess
    try:
        if sys.platform == "win32":
            os.startfile(uri)                      # noqa: S606 — user URL
        elif sys.platform == "darwin":
            subprocess.Popen(["open", uri],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["xdg-open", uri],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def _heartbeat_watch():
    """browser-mode safety: if no client has talked to the server for
    HB_TIMEOUT seconds, nothing is listening — shut down instead of
    polling upstream APIs forever in the background. monotonic clock
    means suspend/resume doesn't count as absence."""
    while True:
        time.sleep(20)
        if time.monotonic() - _hb_last > HB_TIMEOUT:
            try:
                with open(os.path.join(DATA, "launch.log"), "a") as f:
                    f.write(f"{time.ctime()} no clients for {HB_TIMEOUT}s — auto-shutdown\n")
            except Exception:
                pass
            os._exit(0)


def _instance_lock():
    """hold an exclusive lock for the process lifetime — raceproof
    unlike the ping probe (two simultaneous launches both passed it).
    returns the open file (keeps the lock) or None if already held."""
    try:
        os.makedirs(DATA, exist_ok=True)
        lf = open(os.path.join(DATA, "whalewatch.lock"), "w")
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return lf
    except Exception:
        return None


if __name__ == "__main__":
    port = int(os.environ.get("WHALEWATCH_PORT", "8899"))
    for i, a in enumerate(sys.argv):
        if a == "--port" and i + 1 < len(sys.argv):
            port = int(sys.argv[i + 1])
    # already running? don't spawn a twin that fights for ports and
    # writes data/ in another folder — hand the user a tab on the
    # live instance instead (probe shape only our server answers)
    _lock = _instance_lock()
    if _lock is None:
        # another copy holds the lock — hand the user a tab on it
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/ping", timeout=2) as r:
                if json.load(r).get("app") == "whalewatch":
                    print(f"whalewatch already running on :{port}")
                    if "--no-browser" not in sys.argv:
                        webbrowser.open(f"http://127.0.0.1:{port}")
                    sys.exit(0)
        except Exception:
            pass
        print("whalewatch already running (lock held) — exiting")
        sys.exit(0)
    # bind first — on a foreign machine the default port may be taken,
    # and opening the browser to a dead port just shows a 404
    httpd = None
    for cand in range(port, port + 10):
        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", cand), H)
            port = cand
            break
        except OSError:
            continue
    if httpd is None:
        sys.exit(f"no free port in {port}–{port + 9}")
    print(f"whalewatch on http://127.0.0.1:{port} — data dir {DATA}")
    _whale_hist_load()
    _whale_events_load()
    threading.Thread(target=_heartbeat_watch, daemon=True).start()
    threading.Thread(target=_whale_loop, daemon=True).start()
    # warm the chart asset list in the background — nothing user-facing
    # may ever block on the scan, but the picker wants it early
    threading.Thread(target=lambda: api_assets(), daemon=True).start()
    windowed = "--window" in sys.argv or "--windowed" in sys.argv
    if windowed:
        # native window preferred: server runs on a daemon thread,
        # pywebview owns the main thread; closing the window exits.
        # Any failure (no pywebview, no WebKit on the machine) falls
        # through to browser mode — the app still works for everyone.
        # GDK_BACKEND=x11: GTK3/Wayland's get_monitor(0) returns None
        # on some desktops and crashes pywebview init — the XWayland
        # path enumerates monitors correctly everywhere.
        # WEBKIT_DISABLE_SANDBOX: Ubuntu's AppArmor blocks the
        # unprivileged user namespaces WebKit's bubblewrap sandbox
        # needs → "failed to send zygote boot message". The window
        # only ever renders our own localhost page, so the renderer
        # sandbox buys nothing here.
        os.environ.setdefault("GDK_BACKEND", "x11")
        os.environ.setdefault(
            "WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS", "1")
        if sys.platform in ("win32", "darwin"):
            # native webviews on these platforms are chromium/webkit-wk —
            # solid, unlike the Linux WebKitGTK mess. pywebview is fine here.
            try:
                import webview
                threading.Thread(target=httpd.serve_forever,
                                 daemon=True).start()

                class _Api:
                    def open_url(self, uri):
                        _open_external(uri)

                win = webview.create_window(
                    "whalewatch", f"http://127.0.0.1:{port}",
                    width=1440, height=900, min_size=(960, 600),
                    js_api=_Api())
                webview.start()
                os._exit(0)
            except Exception as e:
                print(f"windowed mode unavailable ({e}) — using browser")
                try:
                    os.makedirs(DATA, exist_ok=True)
                    with open(os.path.join(DATA, "launch.log"), "a") as f:
                        f.write(f"{time.ctime()} windowed failed: {e}\n")
                except Exception:
                    pass
                # fall through — the GTK attempt below no-ops instantly
                # on non-Linux and normal browser mode takes over
        try:
            # drive WebKitGTK directly — pywebview's injected bridge was
            # implicated in page scripts dying inside the window while
            # the same engine rendered the same page fine standalone.
            import gi
            gi.require_version("WebKit2", "4.1")
            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk, WebKit2
            threading.Thread(target=httpd.serve_forever,
                             daemon=True).start()
            win = Gtk.Window(title="whalewatch")
            win.set_default_size(1440, 900)
            win.set_size_request(960, 600)
            wv = WebKit2.WebView()
            win.add(wv)
            win.connect("destroy", lambda *_: Gtk.main_quit())
            win.show_all()

            # external links (hypurrscan etc.) must leave the app window
            # and open in the system browser. target=_blank first hits the
            # "create" signal — answering with the same webview turns it
            # into an in-view navigation, which decide-policy then catches.
            def _policy(_wv, decision, dtype):
                # NAVIGATION_ACTION = normal clicks, NEW_WINDOW_ACTION =
                # target=_blank. Both: external links leave the app window
                # and open in the system browser instead.
                if dtype in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                             WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
                    try:
                        uri = decision.get_navigation_action().get_request().get_uri() or ""
                    except Exception:
                        uri = ""
                    if uri and not uri.startswith(("http://127.0.0.1", "http://localhost")):
                        decision.ignore()
                        _open_external(uri)
                        return True
                return False
            wv.connect("decide-policy", _policy)

            wv.load_uri(f"http://127.0.0.1:{port}")
            Gtk.main()
            os._exit(0)             # window closed — take the server down
        except Exception as e:
            print(f"windowed mode unavailable ({e}) — using browser")
            try:
                os.makedirs(DATA, exist_ok=True)
                with open(os.path.join(DATA, "launch.log"), "a") as f:
                    f.write(f"{time.ctime()} windowed failed: {e}\n")
            except Exception:
                pass
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda:
            webbrowser.open(f"http://127.0.0.1:{port}")).start()
    httpd.serve_forever()
