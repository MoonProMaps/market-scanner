"""Live monitor for unusual volume + volatility on the watchlist.

Architecture:
- Main thread: Tkinter UI (dashboard window).
- Background thread: asyncio event loop running the scanner.
- Scanner pushes status/alerts into the UI via a thread-safe queue.

The scanner builds 20-day baselines once, then polls Alpaca's batched
"latest bars" endpoint every POLL_INTERVAL_SECONDS, evaluates each new minute
bar against RVOL/z-score/ATR/%-move rules, and fires Discord + UI alerts.
"""
import asyncio
import logging
import threading
from datetime import date, datetime

import pytz

import config
import notify
from detection import Baseline, build_baseline, evaluate, in_active_window, market_open_now
from market_data import MarketDataClient
from options import TradierClient
# Tkinter dashboard for desktop runs; on a headless host (Render — no display,
# no _tkinter) importing `ui` raises ImportError, so fall back to a no-op UI and
# let the scanner run as a pure background service. Force it with HEADLESS=1.
import os
try:
    if os.environ.get("HEADLESS") == "1":
        raise ImportError("HEADLESS=1 requested")
    from ui import ScannerUI, UILogHandler
except ImportError:
    from headless_ui import ScannerUI, UILogHandler

ET = pytz.timezone("America/New_York")
log = logging.getLogger("scanner")


def _setup_logging(ui: ScannerUI) -> None:
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.INFO)

    # Console handler (still useful when run.bat keeps the cmd window open)
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s | %(message)s"))
    root.addHandler(console)

    # UI handler
    root.addHandler(UILogHandler(ui))

    # Silence noisy third-party loggers — we only care about their warnings/errors
    for noisy in ("httpx", "httpcore", "asyncio", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


# ── Scanner ────────────────────────────────────────────────

async def build_all_baselines(
    client: MarketDataClient, tickers: list[str], today: date, ui: ScannerUI
) -> dict[str, Baseline]:
    uncached = [
        t for t in tickers
        if not (config.BASELINE_CACHE_DIR / f"{t}_{today.isoformat()}.json").exists()
    ]
    est_seconds = len(uncached) * (60.0 / max(config.REQUESTS_PER_MINUTE, 1))
    log.info(
        "building baselines: %d tickers (%d uncached). Est ~%.1f min",
        len(tickers), len(uncached), est_seconds / 60,
    )
    ui.post_event("status", phase="starting",
        text=f"Building baselines… (~{est_seconds/60:.1f} min)", tickers=len(tickers))

    baselines: dict[str, Baseline] = {}
    for i, t in enumerate(tickers, 1):
        try:
            baselines[t] = await build_baseline(client, t, today)
            if i % 10 == 0:
                ui.post_event("status", phase="starting",
                    text=f"Building baselines… {i}/{len(tickers)}", tickers=len(tickers))
            if i % 25 == 0:
                log.info("  baseline progress: %d / %d", i, len(tickers))
        except Exception as e:
            log.warning("  %s: baseline failed: %s", t, e)

    log.info("baselines ready: %d / %d", len(baselines), len(tickers))
    return baselines


async def prefetch_today(
    client: MarketDataClient, tickers: list[str], today: date, ui: ScannerUI
) -> dict[str, list[dict]]:
    ui.post_event("status", phase="starting", text="Prefetching today's bars…",
        tickers=len(tickers))
    log.info("prefetching today's bars-so-far (batched)…")
    try:
        out = await client.today_minute_aggs_batched(tickers, today)
    except Exception as e:
        log.warning("batched prefetch failed (%s); starting with empty buffers", e)
        return {t: [] for t in tickers}
    nonempty = sum(1 for v in out.values() if v)
    log.info("prefetched today's bars for %d / %d tickers", nonempty, len(tickers))
    return out


async def poll_once(
    client: MarketDataClient,
    tickers: list[str],
    buffers: dict[str, list[dict]],
    baselines: dict[str, Baseline],
    last_alert_t: dict[str, int],
) -> None:
    cooldown_ms = config.ALERT_COOLDOWN_MINUTES * 60 * 1000
    try:
        latest = await client.latest_bars(tickers)
    except Exception as e:
        log.warning("latest_bars failed: %s", e)
        return

    for sym, bar in latest.items():
        if sym not in baselines:
            continue
        buf = buffers.setdefault(sym, [])
        if buf and buf[-1]["t"] >= bar["t"]:
            continue
        buf.append(bar)

        signal = evaluate(sym, buf, baselines[sym])
        if signal is None:
            continue
        if bar["t"] - last_alert_t.get(sym, 0) < cooldown_ms:
            continue
        last_alert_t[sym] = bar["t"]
        log.info("SIGNAL %s", signal)
        await notify.send(signal)


async def scanner_main(ui: ScannerUI):
    notify.set_ui(ui)

    tradier = TradierClient()
    notify.set_tradier(tradier)
    if tradier.enabled:
        log.info("Tradier contract suggestions: ON")
    else:
        log.info("Tradier contract suggestions: OFF (no TRADIER_API_KEY)")

    tickers = config.load_watchlist()
    log.info("watchlist: %d tickers (from %s)", len(tickers), config.WATCHLIST_PATH)
    ui.post_event("status", phase="starting",
        text="Loading watchlist…", tickers=len(tickers))

    client = MarketDataClient()
    today = datetime.now(ET).date()

    baselines = await build_all_baselines(client, tickers, today, ui)
    if not baselines:
        log.error("no baselines built — check Alpaca credentials and watchlist")
        ui.post_event("status", phase="error", text="Baseline build failed")
        await client.close()
        return

    active = list(baselines.keys())
    buffers = await prefetch_today(client, active, today, ui)
    last_alert_t: dict[str, int] = {}

    log.info("entering poll loop (every %ds)", config.POLL_INTERVAL_SECONDS)
    daily_hits: dict[str, object] = {}  # contract -> biggest UOASignal seen today
    try:
        tasks = [price_loop(client, active, buffers, baselines, last_alert_t, ui)]
        if config.UOA_ENABLED and tradier.enabled:
            log.info("UOA scan: ON (every %dm, expiries %d-%dd out, vol/OI>=%.0fx, premium>=$%.0fk); recap at %s ET",
                     config.UOA_SCAN_MINUTES, config.UOA_MIN_DTE, config.UOA_MAX_DTE,
                     config.UOA_VOL_OI_RATIO,
                     config.UOA_MIN_PREMIUM / 1000, config.UOA_RECAP_TIME)
            tasks.append(uoa_loop(tradier, active, ui, daily_hits))
            tasks.append(recap_loop(daily_hits))
        else:
            log.info("UOA scan: OFF")
        await asyncio.gather(*tasks)
    finally:
        await client.close()
        await tradier.close()


async def recap_loop(daily_hits):
    """Once a day at UOA_RECAP_TIME (ET), post the top-5 biggest UOA of the day.
    Clears the ledger at the start of each new calendar day."""
    try:
        rh, rm = (int(x) for x in config.UOA_RECAP_TIME.split(":"))
    except Exception:
        rh, rm = 16, 2
    ledger_date = None
    posted = False
    while True:
        now = datetime.now(ET)
        if now.date() != ledger_date:
            daily_hits.clear()
            ledger_date = now.date()
            posted = False
        # Fire once, on a weekday, in the minute window after the target time.
        if (not posted and now.weekday() < 5
                and (now.hour, now.minute) >= (rh, rm) and now.hour < 17):
            posted = True
            top5 = sorted(daily_hits.values(), key=lambda s: s.premium, reverse=True)[:5]
            if top5:
                log.info("posting daily UOA recap (%d names)", len(top5))
                await notify.send_uoa_recap(top5)
        await asyncio.sleep(30)


async def price_loop(client, active, buffers, baselines, last_alert_t, ui):
    while True:
        now_et = datetime.now(ET)
        if not in_active_window(now_et):
            ui.post_event("status", phase="sleeping",
                text=f"Market closed ({now_et.strftime('%H:%M ET')}) — sleeping",
                tickers=len(active),
                last_poll=datetime.now().strftime("%H:%M:%S"))
            await asyncio.sleep(60)
            continue

        ui.post_event("status", phase="polling",
            text="Polling…", tickers=len(active),
            last_poll=datetime.now().strftime("%H:%M:%S"))
        await poll_once(client, active, buffers, baselines, last_alert_t)
        ui.post_event("status", phase="running",
            text=f"Watching {len(active)} tickers",
            tickers=len(active),
            last_poll=datetime.now().strftime("%H:%M:%S"))
        await asyncio.sleep(config.POLL_INTERVAL_SECONDS)


async def uoa_loop(tradier, tickers, ui, daily_hits):
    """Scan each ticker's nearest-expiry chain for unusual options activity.
    Runs concurrently with the price loop; paced by the Tradier rate limiter.

    Collect every hit in a pass, rank by premium, drop ones still in
    cooldown, send all (biggest money first) with a stagger. Every hit also
    feeds the daily ledger (peak premium per contract) for the 3:50 recap."""
    import uoa
    last_uoa_t: dict[str, float] = {}  # contract -> last alert epoch seconds
    cooldown = config.UOA_COOLDOWN_MINUTES * 60

    while True:
        now_et = datetime.now(ET)
        if not market_open_now(now_et):
            await asyncio.sleep(60)
            continue

        # 1) Collect all qualifying hits this pass.
        found = []
        for ticker in tickers:
            if not market_open_now(datetime.now(ET)):
                break
            try:
                sig = await uoa.scan_ticker(tradier, ticker)
            except Exception as e:
                log.warning("UOA scan %s failed: %s", ticker, e)
                continue
            if sig is not None:
                found.append(sig)

        # Feed the daily ledger — keep the biggest premium seen per contract.
        for sig in found:
            prev = daily_hits.get(sig.contract)
            if prev is None or sig.premium > prev.premium:
                daily_hits[sig.contract] = sig

        # 2) Rank by premium (biggest money first); cooldown is the only gate.
        found.sort(key=lambda s: s.premium, reverse=True)
        now_s = datetime.now().timestamp()
        sent = 0
        for sig in found:
            if now_s - last_uoa_t.get(sig.contract, 0) < cooldown:
                continue
            last_uoa_t[sig.contract] = now_s
            log.info("UOA %s vol/OI %.1fx premium $%.0f",
                     sig.contract, sig.vol_oi_ratio, sig.premium)
            await notify.send_uoa(sig)
            sent += 1
            await asyncio.sleep(config.UOA_SEND_STAGGER_SECONDS)

        log.info("UOA pass: %d candidates, %d sent; next in %dm",
                 len(found), sent, config.UOA_SCAN_MINUTES)
        await asyncio.sleep(config.UOA_SCAN_MINUTES * 60)


def _run_scanner_thread(ui: ScannerUI):
    try:
        asyncio.run(scanner_main(ui))
    except Exception:
        log.exception("scanner crashed")
        ui.post_event("status", phase="error", text="Scanner crashed — see log")


def main():
    # Windows consoles default to cp1252, which can't encode emoji in log
    # lines. Force UTF-8 so logging never crashes the scanner thread.
    import sys
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    ui = ScannerUI()
    _setup_logging(ui)
    t = threading.Thread(target=_run_scanner_thread, args=(ui,), daemon=True)
    t.start()
    ui.run()


if __name__ == "__main__":
    main()
