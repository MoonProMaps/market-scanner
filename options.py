"""Tradier options client — picks a contract for a spike alert.

Selection rules (per user spec):
- Direction up -> call, down -> put
- Nearest weekly expiration (soonest expiry >= today)
- Delta in [CONTRACT_DELTA_LO, CONTRACT_DELTA_HI] (default 0.20–0.29)
- Must clear a liquidity floor (open interest >= CONTRACT_MIN_OI)
- Output is just "TICKER STRIKE C/P MM/DD" — no price, no greeks shown

This runs OFF the alert hot-path (see notify.py) so it never delays a spike
notification. Uses Tradier production market data.
"""
from __future__ import annotations

import asyncio
import datetime
import logging

import httpx

import config

log = logging.getLogger(__name__)

BASE = "https://api.tradier.com/v1"


class _RateLimiter:
    """At most `rate_per_minute` acquires per 60s, across all callers."""

    def __init__(self, rate_per_minute: int):
        self.interval = 60.0 / max(rate_per_minute, 1)
        self._lock = asyncio.Lock()
        self._next = 0.0

    async def acquire(self):
        async with self._lock:
            loop = asyncio.get_event_loop()
            now = loop.time()
            if self._next - now > 0:
                await asyncio.sleep(self._next - now)
                now = loop.time()
            self._next = now + self.interval


class TradierClient:
    def __init__(self, token: str = config.TRADIER_API_KEY):
        self._enabled = bool(token)
        self._client = httpx.AsyncClient(
            timeout=10.0,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            },
        )
        self._limiter = _RateLimiter(config.TRADIER_REQUESTS_PER_MINUTE)

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def close(self):
        await self._client.aclose()

    async def _get(self, path: str, params: dict) -> dict:
        for attempt in range(5):
            await self._limiter.acquire()
            r = await self._client.get(f"{BASE}{path}", params=params)
            if r.status_code == 429:
                wait = min(2 ** attempt, 20)
                log.warning("tradier rate limited; sleeping %ss", wait)
                await asyncio.sleep(wait)
                continue
            r.raise_for_status()
            return r.json()
        raise RuntimeError(f"tradier rate limited repeatedly on {path}")

    async def nearest_expiration(self, symbol: str) -> str | None:
        data = await self._get(
            "/markets/options/expirations",
            {"symbol": symbol, "includeAllRoots": "true"},
        )
        exps = (data.get("expirations") or {}).get("date")
        if not exps:
            return None
        if isinstance(exps, str):
            exps = [exps]
        # Honor a days-to-expiry window: skip 0DTE (MIN_DTE) and never go past
        # MAX_DTE (default 3 weeks). Soonest expiry inside the window wins.
        today = datetime.date.today()
        lo = (today + datetime.timedelta(days=config.CONTRACT_MIN_DTE)).isoformat()
        hi = (today + datetime.timedelta(days=config.CONTRACT_MAX_DTE)).isoformat()
        window = sorted(e for e in exps if lo <= e <= hi)
        return window[0] if window else None

    async def expirations_within(self, symbol: str, min_dte: int, max_dte: int) -> list[str]:
        """Every expiration between min_dte and max_dte days out, soonest first."""
        data = await self._get(
            "/markets/options/expirations",
            {"symbol": symbol, "includeAllRoots": "true"},
        )
        exps = (data.get("expirations") or {}).get("date")
        if not exps:
            return []
        if isinstance(exps, str):
            exps = [exps]
        today = datetime.date.today()
        lo = (today + datetime.timedelta(days=min_dte)).isoformat()
        hi = (today + datetime.timedelta(days=max_dte)).isoformat()
        return sorted(e for e in exps if lo <= e <= hi)

    async def chain(self, symbol: str, expiration: str) -> list[dict]:
        data = await self._get(
            "/markets/options/chains",
            {"symbol": symbol, "expiration": expiration, "greeks": "true"},
        )
        opts = (data.get("options") or {}).get("option")
        if not opts:
            return []
        if isinstance(opts, dict):
            opts = [opts]
        return opts

    async def quote(self, symbol: str) -> float | None:
        """Last traded price of the underlying, or None."""
        data = await self._get("/markets/quotes", {"symbols": symbol})
        q = (data.get("quotes") or {}).get("quote")
        if not q:
            return None
        if isinstance(q, list):
            q = q[0]
        last = q.get("last")
        return float(last) if last is not None else None


def _format_contract(ticker: str, strike: float, is_call: bool, expiration: str) -> str:
    cp = "C" if is_call else "P"
    strike_str = f"{strike:g}"  # 145.0 -> "145", 7.5 -> "7.5"
    return f"{ticker} {strike_str}{cp}"


async def suggest_contract(client: TradierClient, ticker: str, direction: str) -> str | None:
    """Return a readable contract string for the alert, or None if nothing fits."""
    if not client.enabled or direction not in ("up", "down"):
        return None

    want_call = direction == "up"
    want_type = "call" if want_call else "put"

    expiration = await client.nearest_expiration(ticker)
    if not expiration:
        log.info("no expirations for %s", ticker)
        return None

    opts = await client.chain(ticker, expiration)

    # HARD requirement: the contract's delta MUST be inside [LO, HI].
    # No "closest to ITM" fallback — if nothing qualifies, suggest nothing.
    in_window: list[tuple[int, dict]] = []
    for o in opts:
        if o.get("option_type") != want_type:
            continue
        greeks = o.get("greeks") or {}
        delta = greeks.get("delta")
        if delta is None:
            continue
        adelta = abs(float(delta))
        if not (config.CONTRACT_DELTA_LO <= adelta <= config.CONTRACT_DELTA_HI):
            continue
        oi = int(o.get("open_interest") or 0)
        if oi < config.CONTRACT_MIN_OI:
            continue
        in_window.append((oi, o))

    if not in_window:
        log.info("no %s in delta %.2f-%.2f for %s %s",
                 want_type, config.CONTRACT_DELTA_LO, config.CONTRACT_DELTA_HI,
                 ticker, expiration)
        return None

    # Among in-window contracts, take the most liquid (highest open interest).
    in_window.sort(key=lambda c: -c[0])
    chosen = in_window[0][1]
    return _format_contract(ticker, float(chosen["strike"]), want_call, expiration)
