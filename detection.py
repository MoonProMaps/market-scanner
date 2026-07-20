"""Detection logic — RVOL, volume z-score, ATR expansion, % move.

A bar dict has keys: t (epoch ms UTC), o, h, l, c, v.
"""
from __future__ import annotations

import json
import logging
import statistics
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytz

import config
from market_data import MarketDataClient

log = logging.getLogger(__name__)

ET = pytz.timezone("America/New_York")
MARKET_OPEN = (9, 30)
MARKET_CLOSE = (16, 0)


def epoch_ms_to_et(ts_ms: int) -> datetime:
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).astimezone(ET)


def minute_of_day(dt: datetime) -> int:
    """Minutes since midnight ET — used as the time-of-day key."""
    return dt.hour * 60 + dt.minute


def in_active_window(now_et: datetime) -> bool:
    open_min = MARKET_OPEN[0] * 60 + MARKET_OPEN[1] + config.SKIP_FIRST_MINUTES
    close_min = MARKET_CLOSE[0] * 60 + MARKET_CLOSE[1] - config.SKIP_LAST_MINUTES
    return open_min <= minute_of_day(now_et) < close_min


def market_open_now(now_et: datetime) -> bool:
    """Full regular session 9:30–16:00 ET, Mon–Fri (no skip windows).
    Used by the UOA scan, which wants early-session flow too."""
    if now_et.weekday() >= 5:  # Sat/Sun
        return False
    open_min = MARKET_OPEN[0] * 60 + MARKET_OPEN[1]
    close_min = MARKET_CLOSE[0] * 60 + MARKET_CLOSE[1]
    return open_min <= minute_of_day(now_et) < close_min


@dataclass
class Baseline:
    """Per-ticker time-of-day volume baseline computed from the last 20 trading days."""
    ticker: str
    avg_minute_volume: dict[int, float]   # minute_of_day -> avg volume
    avg_daily_volume: float

    def expected_vol(self, dt_et: datetime) -> float:
        return self.avg_minute_volume.get(minute_of_day(dt_et), 0.0)

    def to_json(self) -> dict:
        return {
            "ticker": self.ticker,
            "avg_minute_volume": {str(k): v for k, v in self.avg_minute_volume.items()},
            "avg_daily_volume": self.avg_daily_volume,
        }

    @classmethod
    def from_json(cls, data: dict) -> "Baseline":
        return cls(
            ticker=data["ticker"],
            avg_minute_volume={int(k): float(v) for k, v in data["avg_minute_volume"].items()},
            avg_daily_volume=float(data["avg_daily_volume"]),
        )


async def build_baseline(client: MarketDataClient, ticker: str, today: date) -> Baseline:
    """Pull the last 20 trading days of 1-min bars; derive avg minute volume by minute-of-day
    AND avg daily volume from the same data. One REST call per ticker."""
    cache = config.BASELINE_CACHE_DIR / f"{ticker}_{today.isoformat()}.json"
    if cache.exists():
        return Baseline.from_json(json.loads(cache.read_text()))

    end = today - timedelta(days=1)
    start = end - timedelta(days=config.BASELINE_DAYS * 2)  # extra to cover weekends/holidays

    bars = await client.minute_aggs(ticker, start, end)

    by_minute: dict[int, list[float]] = {}
    by_date: dict[str, float] = {}
    for b in bars:
        dt = epoch_ms_to_et(b["t"])
        m = minute_of_day(dt)
        by_minute.setdefault(m, []).append(b["v"])
        d_key = dt.date().isoformat()
        by_date[d_key] = by_date.get(d_key, 0.0) + b["v"]

    avg_minute = {m: statistics.mean(vs) for m, vs in by_minute.items() if vs}
    daily_vols = sorted(by_date.values())[-config.BASELINE_DAYS:]
    avg_daily = statistics.mean(daily_vols) if daily_vols else 0.0

    baseline = Baseline(ticker=ticker, avg_minute_volume=avg_minute, avg_daily_volume=avg_daily)
    cache.write_text(json.dumps(baseline.to_json()))
    return baseline


def _sign(x: float) -> int:
    return 1 if x > 0 else -1 if x < 0 else 0


def _classify_bias(
    pct_move: float,
    day_pct: float,
    roc_pct: float,
    rvol: float,
) -> str:
    """Decide whether this alert leans continuation, exhaustion, or reversal.

    Rules (checked in order):

    1. REVERSAL — bar fires opposite the day's direction on an extended day.
       Stock is down ≥3% on the day and now ripping up (or vice versa).
       Often the start of a snap-back / fade trade setup.

    2. EXHAUSTION — bar aligned with day AND day already extended (≥4%)
       AND climactic volume (RVOL ≥ 6) AND sharp recent momentum (10-min
       ROC ≥ 2% same direction). This is the textbook capitulation /
       blow-off pattern. Move has likely already played out.

    3. CONTINUATION — bar aligned with day, day move moderate (0.5%–4%),
       recent ROC aligned in same direction. Move has room to extend
       and momentum is building, not climaxing.

    4. NEUTRAL — anything that doesn't fit cleanly. Could go either way.
    """
    bar_dir = _sign(pct_move)
    day_dir = _sign(day_pct)
    roc_dir = _sign(roc_pct)

    aligned_with_day = bar_dir != 0 and bar_dir == day_dir
    aligned_with_roc = bar_dir != 0 and bar_dir == roc_dir

    # 1. Counter-trend on extended day → reversal setup
    if bar_dir != 0 and day_dir != 0 and bar_dir != day_dir and abs(day_pct) >= 0.03:
        return "reversal"

    # 2. Aligned + extended + climactic = exhaustion
    if (
        aligned_with_day
        and aligned_with_roc
        and abs(day_pct) >= 0.04
        and rvol >= 6.0
        and abs(roc_pct) >= 0.02
    ):
        return "exhaustion"

    # 3. Aligned + moderate move + momentum building = continuation
    if (
        aligned_with_day
        and aligned_with_roc
        and 0.005 <= abs(day_pct) <= 0.04
    ):
        return "continuation"

    return "neutral"


def true_range(bar: dict, prev_close: float | None) -> float:
    high, low, close = bar["h"], bar["l"], bar["c"]
    if prev_close is None:
        return high - low
    return max(high - low, abs(high - prev_close), abs(low - prev_close))


def atr(bars: list[dict], period: int = 14) -> float:
    if len(bars) < 2:
        return 0.0
    trs = []
    for i, b in enumerate(bars):
        prev_close = bars[i - 1]["c"] if i > 0 else None
        trs.append(true_range(b, prev_close))
    window = trs[-period:]
    return statistics.mean(window) if window else 0.0


@dataclass
class Signal:
    ticker: str
    bar_time_et: datetime
    close: float
    pct_move: float
    rvol: float
    zscore: float
    range_atr_ratio: float
    day_pct: float  # % change from today's open — context, not a trigger
    roc_pct: float  # 10-min cumulative move
    direction: str  # "up", "down", or "neutral"
    bias: str  # "continuation", "exhaustion", "reversal", "neutral"
    alert_type: str  # "pop" (single-bar) or "grind" (multi-bar accumulation)
    reasons: list[str]


def evaluate(
    ticker: str,
    today_bars: list[dict],
    baseline: Baseline,
) -> Signal | None:
    """Look at the most recent closed minute bar and decide whether to fire."""
    if len(today_bars) < 15:
        return None

    last = today_bars[-1]
    dt_et = epoch_ms_to_et(last["t"])

    if not in_active_window(dt_et):
        return None

    # Filter: minimum price
    if last["c"] < config.MIN_PRICE:
        return None

    # Filter: minimum average daily volume
    if baseline.avg_daily_volume < config.MIN_AVG_DAILY_VOLUME:
        return None

    expected = baseline.expected_vol(dt_et)
    rvol = (last["v"] / expected) if expected > 0 else 0.0

    recent = today_bars[-21:-1]  # 20 bars before the current one
    recent_vols = [b["v"] for b in recent]
    if len(recent_vols) >= 5:
        mean_v = statistics.mean(recent_vols)
        std_v = statistics.pstdev(recent_vols) or 1.0
        zscore = (last["v"] - mean_v) / std_v
    else:
        zscore = 0.0

    if last["o"] > 0:
        pct_move = (last["c"] - last["o"]) / last["o"]
    else:
        pct_move = 0.0

    bars_for_atr = today_bars[-15:-1]
    cur_range = last["h"] - last["l"]
    a = atr(bars_for_atr, period=14)
    range_atr = (cur_range / a) if a > 0 else 0.0

    # Multi-bar rate of change — catches grinding moves where each
    # individual bar is small but the cumulative move is large.
    roc_pct = 0.0
    roc_window = config.ROC_WINDOW_MINUTES
    if len(today_bars) >= roc_window + 1:
        anchor = today_bars[-roc_window - 1]["c"]
        if anchor > 0:
            roc_pct = (last["c"] - anchor) / anchor

    # Day context: % from today's first-bar open. Lets us flag counter-trend
    # bounces (alert is +2% bar but stock is -9% on the day).
    day_pct = 0.0
    day_open = today_bars[0]["o"] if today_bars else 0
    if day_open > 0:
        day_pct = (last["c"] - day_open) / day_open

    reasons = []
    if rvol >= config.RVOL_THRESHOLD:
        reasons.append(f"RVOL {rvol:.1f}x")
    if zscore >= config.ZSCORE_THRESHOLD:
        reasons.append(f"vol z {zscore:.1f}")
    if abs(pct_move) >= config.PCT_MOVE_THRESHOLD:
        reasons.append(f"{pct_move*100:+.2f}% bar")
    if abs(roc_pct) >= config.ROC_THRESHOLD:
        reasons.append(f"{roc_pct*100:+.2f}% {roc_window}m")
    if range_atr >= config.ATR_MULTIPLIER:
        reasons.append(f"range {range_atr:.1f}x ATR")

    # Require: heavy volume AND a real directional move — either as a single-bar
    # pop OR as a sustained multi-bar grind. The range/ATR signal is reported
    # for context but no longer triggers on its own (it caught too many
    # noise wicks where close ≈ open).
    has_volume = rvol >= config.RVOL_THRESHOLD or zscore >= config.ZSCORE_THRESHOLD
    has_move = (
        abs(pct_move) >= config.PCT_MOVE_THRESHOLD
        or abs(roc_pct) >= config.ROC_THRESHOLD
    )

    if not (has_volume and has_move):
        return None

    # ── Alert type: POP vs GRIND.
    # POP   = the single firing bar itself cleared the 1.5% bar threshold.
    #         Rare, dramatic — news/halt/algo-flow in one minute.
    # GRIND = the bar alone didn't clear 1.5%, but the 10-min accumulation
    #         did. More common, a trend building under the surface.
    # If the bar cleared on its own it's a POP even when the grind also
    # qualified — the explosive single-bar event is the dominant story.
    if abs(pct_move) >= config.PCT_MOVE_THRESHOLD:
        alert_type = "pop"
    else:
        alert_type = "grind"

    # Hard floor: the firing bar must have moved at least MIN_BAR_PCT.
    # Even if 10-min ROC triggers, we want some commitment on the actual
    # firing minute — otherwise we fire on grinds where this exact minute
    # was barely a tick.
    if abs(pct_move) < config.MIN_BAR_PCT:
        return None

    # ── Direction: dominant signal of whatever triggered the fire.
    # If the single bar moved meaningfully, that wins. Otherwise use the
    # multi-bar ROC (because that's what actually caused this alert).
    FLAT = 0.0015  # ±0.15% counts as flat
    ref_pct = pct_move if abs(pct_move) >= abs(roc_pct) else roc_pct
    if ref_pct > FLAT:
        direction = "up"
    elif ref_pct < -FLAT:
        direction = "down"
    else:
        direction = "neutral"

    # ── Bias: continuation vs exhaustion vs reversal.
    # Heuristic classifier that combines bar direction, day move, recent
    # momentum, and volume intensity to suggest whether this signal has
    # more room to run or is more likely the climax of a move.
    bias = _classify_bias(
        pct_move=pct_move,
        day_pct=day_pct,
        roc_pct=roc_pct,
        rvol=rvol,
    )

    return Signal(
        ticker=ticker,
        bar_time_et=dt_et,
        close=last["c"],
        pct_move=pct_move,
        rvol=rvol,
        zscore=zscore,
        range_atr_ratio=range_atr,
        day_pct=day_pct,
        roc_pct=roc_pct,
        direction=direction,
        bias=bias,
        alert_type=alert_type,
        reasons=reasons,
    )
