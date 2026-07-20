"""Unusual Options Activity (UOA) scan.

Across every expiration within the UOA window (UOA_MIN_DTE..UOA_MAX_DTE days
out — default 1..28, i.e. this week through ~4 weeks), flag strikes where:
  - daily volume >= UOA_VOL_OI_RATIO x open interest  (the headline UOA signal)
  - AND cumulative premium (volume x last x 100) >= UOA_MIN_PREMIUM
  - AND volume >= UOA_MIN_VOLUME (noise floor)

This is vol/OI + premium detection from chain snapshots — NOT true OPRA-tape
sweep detection (which needs paid per-trade data with exchange/condition codes).
It surfaces "unusual volume building today," which research shows is the single
most reliable UOA indicator, just without the sweep-vs-block distinction.
"""
from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass

import config
from options import TradierClient

log = logging.getLogger(__name__)

# ticker -> (date_iso, expirations). Expiration lists don't change intraday,
# so fetch once per ticker per day instead of every pass.
_exp_cache: dict[str, tuple[str, list[str]]] = {}


async def _expirations_today(client: TradierClient, ticker: str) -> list[str]:
    today = datetime.date.today().isoformat()
    hit = _exp_cache.get(ticker)
    if hit and hit[0] == today:
        return hit[1]
    exps = await client.expirations_within(ticker, config.UOA_MIN_DTE, config.UOA_MAX_DTE)
    _exp_cache[ticker] = (today, exps)
    return exps


@dataclass
class UOASignal:
    ticker: str
    contract: str          # "NVDA 230C"
    strike: float
    is_call: bool
    volume: int
    open_interest: int
    vol_oi_ratio: float
    premium: float         # dollars
    expiration: str        # YYYY-MM-DD
    underlying: float = 0.0  # stock price at time of alert
    chain_call_prem: float = 0.0  # total call $ traded on the chain
    chain_put_prem: float = 0.0   # total put $ traded on the chain

    @property
    def direction(self) -> str:
        return "up" if self.is_call else "down"

    @property
    def sentiment_pct(self) -> float:
        """Share of chain premium on the call side (0..1). >0.5 = net bullish."""
        total = self.chain_call_prem + self.chain_put_prem
        return (self.chain_call_prem / total) if total > 0 else 0.5

    @property
    def net_premium(self) -> float:
        """Call premium minus put premium across the chain (signed)."""
        return self.chain_call_prem - self.chain_put_prem

    @property
    def otm_pct(self) -> float:
        """How far out-of-the-money, as a fraction of the stock price."""
        if not self.underlying:
            return 0.0
        if self.is_call:
            return (self.strike - self.underlying) / self.underlying
        return (self.underlying - self.strike) / self.underlying

    @property
    def conviction(self) -> str:
        """OTM-distance tier: 'near', 'directional', or 'aggressive'."""
        p = self.otm_pct
        if p >= config.UOA_AGGRESSIVE_OTM_PCT:
            return "aggressive"
        if p >= config.UOA_NEAR_OTM_PCT:
            return "directional"
        return "near"


def _fmt_contract(ticker: str, strike: float, is_call: bool, expiration: str) -> str:
    cp = "C" if is_call else "P"
    y, m, dd = expiration.split("-")
    return f"{ticker} {strike:g}{cp} {int(m)}/{int(dd)}"


async def scan_ticker(client: TradierClient, ticker: str) -> UOASignal | None:
    """Return the single most significant UOA hit (highest premium) across all
    expirations in the UOA window, or None if nothing qualifies."""
    if not client.enabled:
        return None

    expirations = await _expirations_today(client, ticker)
    if not expirations:
        return None

    # Stage 1: contracts passing volume / ratio / premium (moneyness checked next).
    # Also tally call vs put premium across ALL scanned chains for net sentiment.
    candidates = []
    chain_call_prem = 0.0
    chain_put_prem = 0.0
    for expiration in expirations:
        opts = await client.chain(ticker, expiration)
        for o in opts:
            vol = int(o.get("volume") or 0)
            oi = int(o.get("open_interest") or 0)
            last = float(o.get("last") or 0.0)

            # Net-sentiment tally over every traded contract on the chain.
            if vol > 0 and last > 0:
                traded = vol * last * 100.0
                if o.get("option_type") == "call":
                    chain_call_prem += traded
                else:
                    chain_put_prem += traded

            if vol < config.UOA_MIN_VOLUME or oi <= 0 or last <= 0:
                continue
            ratio = vol / oi
            premium = vol * last * 100.0
            if ratio < config.UOA_VOL_OI_RATIO or premium < config.UOA_MIN_PREMIUM:
                continue
            candidates.append({
                "is_call": o.get("option_type") == "call",
                "strike": float(o.get("strike")),
                "vol": vol, "oi": oi, "ratio": ratio, "premium": premium,
                "delta": (o.get("greeks") or {}).get("delta"),
                "expiration": expiration,
            })

    if not candidates:
        return None

    # Stage 2: OTM filter using the LIVE stock price (definitive, not stale delta).
    # A call is OTM only if strike > spot; a put only if strike < spot.
    spot = None
    try:
        spot = await client.quote(ticker)
    except Exception:
        pass

    def is_otm(c) -> bool:
        if spot:
            return (c["strike"] > spot) if c["is_call"] else (c["strike"] < spot)
        # Fallback to delta only if the quote failed.
        d = c["delta"]
        return d is not None and abs(float(d)) < config.UOA_MAX_DELTA

    otm = [c for c in candidates if is_otm(c)]
    if not otm:
        return None

    # Stage 3: conviction — one side must dominate the OTM premium.
    call_prem = sum(c["premium"] for c in otm if c["is_call"])
    put_prem = sum(c["premium"] for c in otm if not c["is_call"])
    total = call_prem + put_prem
    if total <= 0:
        return None
    if max(call_prem, put_prem) / total < config.UOA_DOMINANCE:
        log.info("%s: mixed flow (calls $%.0f vs puts $%.0f) — skipped",
                 ticker, call_prem, put_prem)
        return None

    dominant_calls = call_prem >= put_prem
    side = [c for c in otm if c["is_call"] == dominant_calls]
    w = max(side, key=lambda c: c["premium"])
    return UOASignal(
        ticker=ticker,
        contract=_fmt_contract(ticker, w["strike"], w["is_call"], w["expiration"]),
        strike=w["strike"],
        is_call=w["is_call"],
        volume=w["vol"],
        open_interest=w["oi"],
        vol_oi_ratio=w["ratio"],
        premium=w["premium"],
        expiration=w["expiration"],
        underlying=spot or 0.0,
        chain_call_prem=chain_call_prem,
        chain_put_prem=chain_put_prem,
    )
