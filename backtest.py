"""Replay a past trading day to see what the rules would have fired on.

Usage:
    python backtest.py META 2026-05-27
    python backtest.py SPY,META,NVDA 2026-05-27

Walks forward minute-by-minute through the day, evaluating the rules at each
bar as if it were live. Prints every signal it would have fired.
"""
import asyncio
import sys
from datetime import date, datetime

import config
from detection import Baseline, build_baseline, epoch_ms_to_et, evaluate
from market_data import MarketDataClient


async def replay(tickers: list[str], replay_date: date) -> None:
    client = MarketDataClient()
    try:
        for ticker in tickers:
            print(f"\n=== {ticker} on {replay_date} ===")

            baseline = await build_baseline(client, ticker, replay_date)
            print(f"avg daily vol: {baseline.avg_daily_volume:,.0f}")

            bars = await client.today_minute_aggs(ticker, replay_date)
            print(f"bars: {len(bars)}")

            fired = 0
            last_alert_t = 0
            cooldown_ms = config.ALERT_COOLDOWN_MINUTES * 60 * 1000

            for i in range(15, len(bars)):
                window = bars[: i + 1]
                signal = evaluate(ticker, window, baseline)
                if signal is None:
                    continue
                if window[-1]["t"] - last_alert_t < cooldown_ms:
                    continue
                last_alert_t = window[-1]["t"]
                fired += 1
                bias_tag = {"continuation": "CONT", "exhaustion": "EXH",
                            "reversal": "REV", "neutral": "—"}[signal.bias]
                type_tag = {"pop": "POP", "grind": "GRIND"}[signal.alert_type]
                print(
                    f"  {signal.bar_time_et.strftime('%H:%M')}  "
                    f"${signal.close:.2f}  "
                    f"[{type_tag:>5}]  "
                    f"[{bias_tag:>4}]  "
                    f"{signal.pct_move*100:+.2f}%  "
                    f"day {signal.day_pct*100:+.2f}%  "
                    f"RVOL {signal.rvol:.1f}x  "
                    f"z {signal.zscore:.1f}  "
                    f"-> {' | '.join(signal.reasons)}"
                )
            print(f"total signals: {fired}")
    finally:
        await client.close()


def parse_args() -> tuple[list[str], date]:
    if len(sys.argv) < 3:
        print("usage: python backtest.py TICKER[,TICKER,...] YYYY-MM-DD")
        sys.exit(1)
    tickers = [t.strip().upper() for t in sys.argv[1].split(",")]
    d = datetime.strptime(sys.argv[2], "%Y-%m-%d").date()
    return tickers, d


if __name__ == "__main__":
    tickers, d = parse_args()
    asyncio.run(replay(tickers, d))
