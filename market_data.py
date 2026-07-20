"""Alpaca Markets data client (free tier, IEX feed).

Provides the same interface as the old polygon client so detection.py / main.py
don't care which provider is behind it.

Bar dicts use Polygon-style keys: {t, o, h, l, c, v} where t is epoch ms.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timezone

import httpx

import config

log = logging.getLogger(__name__)

REST_BASE = "https://data.alpaca.markets/v2"


def _iso_to_epoch_ms(iso: str) -> int:
    # Alpaca returns ISO 8601 like "2026-05-26T13:30:00Z" or with offset
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def _bar(b: dict) -> dict:
    return {
        "t": _iso_to_epoch_ms(b["t"]),
        "o": float(b["o"]),
        "h": float(b["h"]),
        "l": float(b["l"]),
        "c": float(b["c"]),
        "v": float(b["v"]),
    }


class RateLimiter:
    """Token-bucket-ish: at most `rate_per_minute` acquires per 60s."""

    def __init__(self, rate_per_minute: int):
        self.interval = 60.0 / max(rate_per_minute, 1)
        self._lock = asyncio.Lock()
        self._next_allowed = 0.0

    async def acquire(self):
        async with self._lock:
            loop = asyncio.get_event_loop()
            now = loop.time()
            wait = self._next_allowed - now
            if wait > 0:
                await asyncio.sleep(wait)
                now = loop.time()
            self._next_allowed = now + self.interval


class MarketDataClient:
    def __init__(
        self,
        key_id: str = config.ALPACA_API_KEY_ID,
        secret: str = config.ALPACA_API_SECRET_KEY,
    ):
        if not key_id or not secret:
            raise RuntimeError(
                "ALPACA_API_KEY_ID / ALPACA_API_SECRET_KEY missing in .env. "
                "Sign up free at https://alpaca.markets, create a paper-trading API key, "
                "and paste both values into .env."
            )
        self._client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                "APCA-API-KEY-ID": key_id,
                "APCA-API-SECRET-KEY": secret,
            },
        )
        self._limiter = RateLimiter(config.REQUESTS_PER_MINUTE)

    async def close(self):
        await self._client.aclose()

    async def _get(self, path: str, params: dict | None = None) -> dict:
        for attempt in range(6):
            await self._limiter.acquire()
            r = await self._client.get(f"{REST_BASE}{path}", params=params)
            if r.status_code == 429:
                wait = min(2 ** attempt, 30)
                log.warning("rate limited; sleeping %ss", wait)
                await asyncio.sleep(wait)
                continue
            if r.status_code >= 400:
                log.warning("alpaca %s: %s %s", path, r.status_code, r.text[:300])
            r.raise_for_status()
            return r.json()
        raise RuntimeError(f"rate limited repeatedly on {path}")

    async def minute_aggs(self, ticker: str, start: date, end: date) -> list[dict]:
        """1-minute bars for one ticker over [start, end] inclusive."""
        start_iso = f"{start.isoformat()}T00:00:00Z"
        end_iso = f"{end.isoformat()}T23:59:59Z"
        out: list[dict] = []
        page_token: str | None = None
        while True:
            params: dict = {
                "timeframe": "1Min",
                "start": start_iso,
                "end": end_iso,
                "limit": 10000,
                "adjustment": "raw",
                "feed": "iex",
            }
            if page_token:
                params["page_token"] = page_token
            data = await self._get(f"/stocks/{ticker}/bars", params)
            for b in (data.get("bars") or []):
                out.append(_bar(b))
            page_token = data.get("next_page_token")
            if not page_token:
                break
        return out

    async def today_minute_aggs(self, ticker: str, today: date) -> list[dict]:
        return await self.minute_aggs(ticker, today, today)

    async def latest_bars(self, tickers: list[str]) -> dict[str, dict]:
        """Latest 1-min bar for each ticker, in a single batched call.

        Returns {ticker: bar_dict}. Tickers with no data are omitted.
        Alpaca caps symbols-per-call around 200; we batch under that.
        """
        out: dict[str, dict] = {}
        batch_size = 150
        for i in range(0, len(tickers), batch_size):
            chunk = tickers[i : i + batch_size]
            params = {
                "symbols": ",".join(chunk),
                "feed": "iex",
            }
            data = await self._get("/stocks/bars/latest", params)
            for sym, b in (data.get("bars") or {}).items():
                out[sym] = _bar(b)
        return out

    async def today_minute_aggs_batched(
        self, tickers: list[str], today: date
    ) -> dict[str, list[dict]]:
        """Today's minute bars for many tickers in one query (paginated).

        Useful for the initial prefetch at startup.
        """
        start_iso = f"{today.isoformat()}T00:00:00Z"
        end_iso = f"{today.isoformat()}T23:59:59Z"
        out: dict[str, list[dict]] = {t: [] for t in tickers}
        batch_size = 150
        for i in range(0, len(tickers), batch_size):
            chunk = tickers[i : i + batch_size]
            page_token: str | None = None
            while True:
                params: dict = {
                    "symbols": ",".join(chunk),
                    "timeframe": "1Min",
                    "start": start_iso,
                    "end": end_iso,
                    "limit": 10000,
                    "adjustment": "raw",
                    "feed": "iex",
                }
                if page_token:
                    params["page_token"] = page_token
                data = await self._get("/stocks/bars", params)
                for sym, bars in (data.get("bars") or {}).items():
                    out.setdefault(sym, []).extend(_bar(b) for b in bars)
                page_token = data.get("next_page_token")
                if not page_token:
                    break
        return out
