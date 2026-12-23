import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).parent

ALPACA_API_KEY_ID = os.environ.get("ALPACA_API_KEY_ID", "").strip()
ALPACA_API_SECRET_KEY = os.environ.get("ALPACA_API_SECRET_KEY", "").strip()
TRADIER_API_KEY = os.environ.get("TRADIER_API_KEY", "").strip()
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
# Full optionable list ships in the repo. A bare filename in WATCHLIST_PATH is
# resolved against this folder (see load_watchlist), so the same value works on
# any host; an absolute path is honored as-is for custom local lists.
WATCHLIST_PATH = os.environ.get("WATCHLIST_PATH", "optionable.csv")

# Contract suggestion (Tradier). Target delta window for the picked option.
CONTRACT_DELTA_LO = float(os.environ.get("CONTRACT_DELTA_LO", 0.20))
CONTRACT_DELTA_HI = float(os.environ.get("CONTRACT_DELTA_HI", 0.29))
# Liquidity floor — skip illiquid contracts that can't be traded cleanly.
CONTRACT_MIN_OI = int(os.environ.get("CONTRACT_MIN_OI", 100))
# Minimum days-to-expiry. 0 = allow same-day 0DTE; 1 = skip 0DTE (next expiry).
CONTRACT_MIN_DTE = int(os.environ.get("CONTRACT_MIN_DTE", 1))
# Maximum days-to-expiry. Never suggest a contract expiring beyond this (3 weeks).
CONTRACT_MAX_DTE = int(os.environ.get("CONTRACT_MAX_DTE", 21))

# Tradier API pacing (shared by contract suggestions + UOA scan).
TRADIER_REQUESTS_PER_MINUTE = int(os.environ.get("TRADIER_REQUESTS_PER_MINUTE", 100))

# ── Unusual Options Activity (UOA) scan ────────────────────
# A second alert type. Scans every expiration in the UOA window per ticker for
# strikes where daily volume >> open interest AND large premium traded.
# NOTE: this is vol/OI + premium detection (not true OPRA-tape sweep detection,
# which needs paid data). It catches "unusual volume building" not per-trade sweeps.
UOA_ENABLED = os.environ.get("UOA_ENABLED", "true").strip().lower() == "true"
# Expiration window: scan EVERY expiry from MIN..MAX days out (weeklies ≈ 4
# chains/ticker at 28d). Separate from CONTRACT_*_DTE, which only governs
# spike-alert contract suggestions.
UOA_MIN_DTE = int(os.environ.get("UOA_MIN_DTE", 1))
UOA_MAX_DTE = int(os.environ.get("UOA_MAX_DTE", 28))
# Fire only when ALL three hold: big volume, volume >> open interest, big premium.
UOA_MIN_VOLUME = int(os.environ.get("UOA_MIN_VOLUME", 10_000))         # contracts
UOA_VOL_OI_RATIO = float(os.environ.get("UOA_VOL_OI_RATIO", 3.0))      # vol >= 3x OI
UOA_MIN_PREMIUM = float(os.environ.get("UOA_MIN_PREMIUM", 10_000_000))  # $ traded at strike
# OTM only — exclude at-the-money and in-the-money. |delta| must be below this.
UOA_MAX_DELTA = float(os.environ.get("UOA_MAX_DELTA", 0.50))
# Premium at/above this gets the "GOLDEN" tag — the absolute monster prints.
UOA_GOLDEN_PREMIUM = float(os.environ.get("UOA_GOLDEN_PREMIUM", 25_000_000))

# ── Mag 7 gate ─────────────────────────────────────────────
# The mega caps trip the thresholds most days purely on their own size, which
# buries the smaller names the scanner exists to surface. So options flow from
# these tickers only goes out as a GOLDEN print (premium >= UOA_GOLDEN_PREMIUM).
# Price/volume spikes are let through since 2026-12-23 (the owner): a spike is
# what makes a Snapback on the site, and a watched NVDA should alert like any
# other name. MAG7_SPIKES=false holds them back again.
# GOOG and GOOGL are both listed — Alphabet trades under two share classes.
MAG7 = {
    s.strip().upper()
    for s in os.environ.get(
        "MAG7_TICKERS", "AAPL,MSFT,NVDA,GOOGL,GOOG,AMZN,META,TSLA"
    ).split(",")
    if s.strip()
}
MAG7_GOLDEN_ONLY = os.environ.get("MAG7_GOLDEN_ONLY", "true").strip().lower() == "true"
MAG7_SPIKES = os.environ.get("MAG7_SPIKES", "true").strip().lower() == "true"


def passes_mag7_gate(ticker: str, premium: float | None = None) -> bool:
    """False when a Mag 7 alert must be dropped.

    `premium` is the UOA premium in dollars, and must reach GOLDEN. Pass None
    for alerts that have no premium (price/volume spikes): those follow
    MAG7_SPIKES instead.
    """
    if not MAG7_GOLDEN_ONLY:
        return True
    if ticker.strip().upper() not in MAG7:
        return True
    if premium is None:
        return MAG7_SPIKES
    return premium >= UOA_GOLDEN_PREMIUM
# Conviction: dominant side (calls or puts) must own at least this share of the
# qualifying premium on the chain — otherwise flow is two-sided/hedged, skip.
UOA_DOMINANCE = float(os.environ.get("UOA_DOMINANCE", 0.70))
# OTM-distance conviction tiers:
#   < NEAR  -> NEAR-MONEY (modest, could be hedging)
#   NEAR..AGG -> DIRECTIONAL (the smart-money sweet spot)
#   >= AGG  -> AGGRESSIVE (far OTM, betting on a big fast move / catalyst)
UOA_NEAR_OTM_PCT = float(os.environ.get("UOA_NEAR_OTM_PCT", 0.03))
UOA_AGGRESSIVE_OTM_PCT = float(os.environ.get("UOA_AGGRESSIVE_OTM_PCT", 0.07))
# Daily recap: post the day's top-5 biggest UOA at this ET time (HH:MM).
UOA_RECAP_TIME = os.environ.get("UOA_RECAP_TIME", "15:50")

# ── Double Signal combo ────────────────────────────────────
# Fire a combined alert when the SAME ticker throws a price spike AND unusual
# option activity in the SAME direction within the window.
COMBO_ENABLED = os.environ.get("COMBO_ENABLED", "true").strip().lower() == "true"
COMBO_WINDOW_MINUTES = int(os.environ.get("COMBO_WINDOW_MINUTES", 30))
COMBO_COOLDOWN_MINUTES = int(os.environ.get("COMBO_COOLDOWN_MINUTES", 60))
UOA_SCAN_MINUTES = int(os.environ.get("UOA_SCAN_MINUTES", 10))       # full-watchlist cadence
UOA_COOLDOWN_MINUTES = int(os.environ.get("UOA_COOLDOWN_MINUTES", 120))  # per-contract
# Gate: max alerts sent per scan pass (top N by premium). Caps the flood.
# Seconds between sends so they don't wall into Discord at once.
UOA_SEND_STAGGER_SECONDS = float(os.environ.get("UOA_SEND_STAGGER_SECONDS", 1.5))

RVOL_THRESHOLD = float(os.environ.get("RVOL_THRESHOLD", 3.0))
ZSCORE_THRESHOLD = float(os.environ.get("ZSCORE_THRESHOLD", 3.0))
PCT_MOVE_THRESHOLD = float(os.environ.get("PCT_MOVE_THRESHOLD", 0.015))
ATR_MULTIPLIER = float(os.environ.get("ATR_MULTIPLIER", 2.0))
MIN_BAR_PCT = float(os.environ.get("MIN_BAR_PCT", 0.0096))
ROC_WINDOW_MINUTES = int(os.environ.get("ROC_WINDOW_MINUTES", 15))
ROC_THRESHOLD = float(os.environ.get("ROC_THRESHOLD", 0.025))

MIN_PRICE = float(os.environ.get("MIN_PRICE", 5.0))
MIN_AVG_DAILY_VOLUME = float(os.environ.get("MIN_AVG_DAILY_VOLUME", 500_000))

POLL_INTERVAL_SECONDS = int(os.environ.get("POLL_INTERVAL_SECONDS", 60))
ALERT_COOLDOWN_MINUTES = int(os.environ.get("ALERT_COOLDOWN_MINUTES", 30))
SKIP_FIRST_MINUTES = int(os.environ.get("SKIP_FIRST_MINUTES", 5))
SKIP_LAST_MINUTES = int(os.environ.get("SKIP_LAST_MINUTES", 5))

REQUESTS_PER_MINUTE = int(os.environ.get("REQUESTS_PER_MINUTE", 150))

BASELINE_DAYS = 20
BASELINE_CACHE_DIR = ROOT / "baseline_cache"
BASELINE_CACHE_DIR.mkdir(exist_ok=True)


def load_watchlist() -> list[str]:
    """Load tickers from WATCHLIST_PATH. One ticker per line (.txt or .csv with a single column)."""
    # Relative paths resolve against this folder so the bundled list is found
    # regardless of the process working directory (Render runs from repo root).
    path = Path(WATCHLIST_PATH)
    if not path.is_absolute():
        path = ROOT / path
    tickers: list[str] = []
    seen: set[str] = set()
    for line in path.read_text().splitlines():
        sym = line.strip().split(",")[0].strip().upper()
        if not sym or sym.startswith("#"):
            continue
        if sym in seen:
            continue
        seen.add(sym)
        tickers.append(sym)
    return tickers
