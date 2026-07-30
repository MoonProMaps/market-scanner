import asyncio
import logging
import time

import httpx

import config
import options
from detection import Signal
from uoa import UOASignal

log = logging.getLogger(__name__)

# Set by main.py at startup.
_ui = None
_tradier: "options.TradierClient | None" = None

# Keep references to background contract-lookup tasks so they aren't GC'd.
_bg_tasks: set[asyncio.Task] = set()


class _ComboTracker:
    """Remembers recent price spikes and UOA hits per ticker so we can fire a
    DOUBLE SIGNAL when both land on the same ticker, same direction, in-window."""

    def __init__(self):
        self.spikes: dict[str, tuple[float, Signal]] = {}
        self.uoas: dict[str, tuple[float, UOASignal]] = {}
        self.last_combo: dict[str, float] = {}

    def _fresh(self, entry):
        if entry is None:
            return None
        ts, obj = entry
        if time.time() - ts > config.COMBO_WINDOW_MINUTES * 60:
            return None
        return obj

    def record_spike(self, s: Signal) -> UOASignal | None:
        """Record a spike; return a matching fresh UOA if one is waiting."""
        self.spikes[s.ticker] = (time.time(), s)
        u = self._fresh(self.uoas.get(s.ticker))
        if u and u.direction == s.direction and self._combo_ready(s.ticker):
            return u
        return None

    def record_uoa(self, u: UOASignal) -> Signal | None:
        """Record a UOA; return a matching fresh spike if one is waiting."""
        self.uoas[u.ticker] = (time.time(), u)
        s = self._fresh(self.spikes.get(u.ticker))
        if s and s.direction == u.direction and self._combo_ready(u.ticker):
            return s
        return None

    def _combo_ready(self, ticker: str) -> bool:
        last = self.last_combo.get(ticker, 0)
        if time.time() - last < config.COMBO_COOLDOWN_MINUTES * 60:
            return False
        self.last_combo[ticker] = time.time()
        return True


_combo = _ComboTracker()


def set_ui(ui) -> None:
    global _ui
    _ui = ui


def set_tradier(client) -> None:
    global _tradier
    _tradier = client


BIAS_TAG = {
    "continuation": "⏩ **CONT**",
    "exhaustion":   "⚠️ **EXH**",
    "reversal":     "🔄 **REV**",
    "neutral":      "",
}

TYPE_TAG = {
    "pop":   "⚡ **POP**",
    "grind": "▰ **GRIND**",
}

# OTM-distance conviction tiers (see config thresholds).
UOA_TIER = {
    "near":        "🔵 NEAR-MONEY",
    "directional": "🎯 DIRECTIONAL",
    "aggressive":  "🔥 AGGRESSIVE",
}

# Trailing divider so consecutive alerts don't run together in Discord.
# Discord has no real horizontal rule, so use a long box-drawing line.
SEP = "─" * 34


def format_signal(s: Signal) -> str:
    dot = {"up": "🟢", "down": "🔴", "neutral": "🟡"}.get(s.direction, "🟡")
    type_tag = TYPE_TAG.get(s.alert_type, "")
    bias_tag = BIAS_TAG.get(s.bias, "")
    tags = "   ".join(t for t in (type_tag, bias_tag) if t)
    tag_suffix = f"   {tags}" if tags else ""
    day_icon = "📈" if s.day_pct >= 0 else "📉"
    return (
        f"{dot} **{s.ticker}** @ ${s.close:.2f}{tag_suffix}\n"
        f"{day_icon} **Day {s.day_pct*100:+.2f}%**"
    )


async def send(s: Signal) -> None:
    """Fire the spike alert immediately. The contract lookup is scheduled as a
    separate background task so it NEVER delays the alert."""
    # A spike has no premium, so a Mag 7 name can never clear the gate here.
    # Returning before the combo tracker also keeps the spike out of any later
    # Double Signal for that ticker.
    if not config.passes_mag7_gate(s.ticker):
        log.info("MAG7 GATE: dropped %s spike (not a GOLDEN print)", s.ticker)
        return

    msg = format_signal(s)

    if _ui is not None:
        _ui.post_event(
            "alert",
            ticker=s.ticker,
            time=s.bar_time_et.strftime("%H:%M"),
            close=s.close,
            pct_move=s.pct_move,
            day_pct=s.day_pct,
            rvol=s.rvol,
            zscore=s.zscore,
            range_atr=s.range_atr_ratio,
            direction=s.direction,
            bias=s.bias,
            alert_type=s.alert_type,
            reasons=" | ".join(s.reasons),
        )

    message_id = None
    if config.DISCORD_WEBHOOK_URL:
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                # wait=true so Discord returns the message body (incl. id),
                # letting us edit it later to append the contract.
                r = await client.post(
                    config.DISCORD_WEBHOOK_URL + "?wait=true",
                    json={"content": f"{msg}\n{SEP}"},
                )
                if r.status_code < 300:
                    message_id = r.json().get("id")
                else:
                    log.warning("discord webhook failed: %s %s", r.status_code, r.text[:200])
            except Exception as e:
                log.warning("discord post error: %s", e)

    _schedule_contract(s, message_id, msg)

    # Combo check: did UOA already fire for this ticker, same direction?
    if config.COMBO_ENABLED and s.direction in ("up", "down"):
        matching_uoa = _combo.record_spike(s)
        if matching_uoa is not None:
            log.info("DOUBLE SIGNAL %s (spike + UOA)", s.ticker)
            await send_combo(s, matching_uoa)


def _schedule_contract(s: Signal, message_id: str | None, base_msg: str) -> None:
    """Fire-and-forget the Tradier contract lookup. Off the alert hot-path."""
    if _tradier is None or not _tradier.enabled:
        return
    if s.direction not in ("up", "down"):
        return
    # Never suggest chasing an exhausted (climactic) move.
    if s.bias == "exhaustion":
        return

    task = asyncio.create_task(_enrich_with_contract(s, message_id, base_msg))
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)


async def _enrich_with_contract(s: Signal, message_id: str | None, base_msg: str) -> None:
    try:
        contract = await options.suggest_contract(_tradier, s.ticker, s.direction)
    except Exception as e:
        log.warning("contract lookup failed for %s: %s", s.ticker, e)
        return
    if not contract:
        return

    # Update the UI row in place.
    if _ui is not None:
        _ui.post_event(
            "contract",
            ticker=s.ticker,
            time=s.bar_time_et.strftime("%H:%M"),
            contract=contract,
        )

    # Edit the existing Discord message to append the contract line.
    if message_id and config.DISCORD_WEBHOOK_URL:
        new_content = f"{base_msg}   ·   💡 **{contract}**\n{SEP}"
        url = f"{config.DISCORD_WEBHOOK_URL}/messages/{message_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                r = await client.patch(url, json={"content": new_content})
                if r.status_code >= 300:
                    log.warning("discord edit failed: %s %s", r.status_code, r.text[:200])
            except Exception as e:
                log.warning("discord edit error: %s", e)


def _human_premium(p: float) -> str:
    if p >= 1_000_000:
        return f"${p/1_000_000:.1f}M"
    return f"${p/1_000:.0f}K"


def format_uoa(u: UOASignal) -> str:
    dot = "🟢" if u.is_call else "🔴"
    bull_bear = "🐂 BULLISH" if u.is_call else "🐻 BEARISH"
    golden = " — GOLDEN" if u.premium >= config.UOA_GOLDEN_PREMIUM else ""
    price = f"  (${u.underlying:.2f})" if u.underlying else ""
    tier = UOA_TIER.get(u.conviction, "")
    otm = f" · {u.otm_pct*100:.1f}% OTM" if u.underlying else ""

    # Net sentiment from the whole chain's call vs put premium (confirms the print).
    sentiment = ""
    if u.chain_call_prem + u.chain_put_prem > 0:
        pct = u.sentiment_pct * 100
        lean = "bullish" if pct >= 50 else "bearish"
        shown = pct if pct >= 50 else 100 - pct
        sentiment = f"\n📊 Chain Flow: **{shown:.0f}% {lean}**"

    # Line 1: what + which contract + stock price
    # Line 2: bull/bear · conviction tier · how far OTM
    # Line 3: the print — volume vs OI · premium
    # Line 4: chain net sentiment (confirmation)
    return (
        f"🌊 **Unusual Option Activity{golden}**  {dot} **{u.contract}**{price}\n"
        f"{bull_bear} · {tier}{otm}\n"
        f"**{u.volume:,} vol vs {u.open_interest:,} OI ({u.vol_oi_ratio:.1f}x) · "
        f"{_human_premium(u.premium)} premium**"
        f"{sentiment}\n"
        f"{SEP}"
    )


def format_combo(s: Signal, u: UOASignal) -> str:
    arrow = "🐂" if s.direction == "up" else "🐻"
    lean = "BULLISH" if s.direction == "up" else "BEARISH"
    type_tag = {"pop": "POP", "grind": "GRIND"}.get(s.alert_type, s.alert_type.upper())
    return (
        f"🌟 **DOUBLE SIGNAL — {s.ticker}**  {arrow} {lean}\n"
        f"⚡ Spike: {type_tag} {s.pct_move*100:+.2f}% bar · day {s.day_pct*100:+.2f}% · RVOL {s.rvol:.1f}x\n"
        f"🌊 Flow: {_human_premium(u.premium)} · **{u.contract}** · {u.vol_oi_ratio:.1f}x vol/OI\n"
        f"_Stock moving AND smart-money positioning — same direction._\n"
        f"{SEP}"
    )


def format_uoa_recap(signals: list[UOASignal]) -> str:
    """Top-5 biggest UOA of the day, ranked by premium."""
    lines = ["📋 **Top 5 Unusual Options Flow — Today**",
             "_today's vol → check tomorrow's OI to see if it rolled over_", ""]
    for i, u in enumerate(signals, 1):
        dot = "🟢" if u.is_call else "🔴"
        tier = UOA_TIER.get(u.conviction, "")
        lines.append(
            f"**{i}.**  {dot} **{u.contract}**  ·  {_human_premium(u.premium)}  ·  {tier}\n"
            f"      **{u.volume:,} vol** / {u.open_interest:,} OI"
        )
    lines.append(SEP)
    return "\n".join(lines)


async def send_uoa_recap(signals: list[UOASignal]) -> None:
    if not signals:
        return
    msg = format_uoa_recap(signals)
    if _ui is not None:
        _ui.post_event("log", line=f"posted daily recap ({len(signals)} names)", level="INFO")
    await _post_discord(msg)


async def _post_discord(content: str) -> None:
    if not config.DISCORD_WEBHOOK_URL:
        return
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            r = await client.post(config.DISCORD_WEBHOOK_URL, json={"content": content})
            if r.status_code >= 300:
                log.warning("discord post failed: %s %s", r.status_code, r.text[:200])
        except Exception as e:
            log.warning("discord post error: %s", e)


async def send_combo(s: Signal, u: UOASignal) -> None:
    msg = format_combo(s, u)
    if _ui is not None:
        _ui.post_event(
            "combo",
            ticker=s.ticker,
            direction=s.direction,
            contract=u.contract,
            premium=u.premium,
            pct_move=s.pct_move,
            rvol=s.rvol,
            alert_type=s.alert_type,
            vol_oi_ratio=u.vol_oi_ratio,
        )
    await _post_discord(msg)


async def send_uoa(u: UOASignal) -> None:
    if not config.passes_mag7_gate(u.ticker, u.premium):
        log.info("MAG7 GATE: dropped %s UOA $%.0f (below the $%.0f GOLDEN bar)",
                 u.ticker, u.premium, config.UOA_GOLDEN_PREMIUM)
        return

    msg = format_uoa(u)

    if _ui is not None:
        _ui.post_event(
            "uoa",
            ticker=u.ticker,
            contract=u.contract,
            direction=u.direction,
            volume=u.volume,
            open_interest=u.open_interest,
            vol_oi_ratio=u.vol_oi_ratio,
            premium=u.premium,
            underlying=u.underlying,
            otm_pct=u.otm_pct,
            conviction=u.conviction,
            sentiment_pct=u.sentiment_pct,
        )

    if config.DISCORD_WEBHOOK_URL:
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                r = await client.post(config.DISCORD_WEBHOOK_URL, json={"content": msg})
                if r.status_code >= 300:
                    log.warning("discord UOA post failed: %s %s", r.status_code, r.text[:200])
            except Exception as e:
                log.warning("discord UOA post error: %s", e)

    # Combo check: did a price spike already fire for this ticker, same direction?
    if config.COMBO_ENABLED:
        matching_spike = _combo.record_uoa(u)
        if matching_spike is not None:
            log.info("DOUBLE SIGNAL %s (UOA + spike)", u.ticker)
            await send_combo(matching_spike, u)
