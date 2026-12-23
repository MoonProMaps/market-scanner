"""Mag 7 gate — run with `python test_mag7_gate.py`.

Covers the predicate and each of the three routes an alert can take out of the
scanner: spike, UOA, and the daily recap ledger.
"""
import asyncio
import types

import config
import notify

fails = []


def check(label, got, want):
    ok = got == want
    print(("pass  " if ok else "FAIL  ") + label + ("" if ok else f"  (got {got!r}, want {want!r})"))
    if not ok:
        fails.append(label)


GOLD = config.UOA_GOLDEN_PREMIUM

print("── the predicate ──")
print(f"   GOLDEN bar = ${GOLD:,.0f};  Mag 7 = {sorted(config.MAG7)}")
for t in ("AAPL", "MSFT", "NVDA", "GOOGL", "GOOG", "AMZN", "META", "TSLA"):
    check(f"{t} spike (no premium) passes", config.passes_mag7_gate(t), True)
    check(f"{t} UOA just under GOLDEN blocked", config.passes_mag7_gate(t, GOLD - 1), False)
    check(f"{t} UOA at GOLDEN passes", config.passes_mag7_gate(t, GOLD), True)
    check(f"{t} UOA over GOLDEN passes", config.passes_mag7_gate(t, GOLD * 2), True)

print("\n── everything else is untouched ──")
for t in ("AMD", "PLTR", "COIN", "SPY", "NFLX", "AVGO", "SMCI"):
    check(f"{t} spike passes", config.passes_mag7_gate(t), True)
    check(f"{t} tiny UOA passes", config.passes_mag7_gate(t, 1), True)

print("\n── case and whitespace don't leak past the gate ──")
check("lowercase aapl small UOA blocked", config.passes_mag7_gate("aapl", 1), False)
check("padded ' TSLA ' small UOA blocked", config.passes_mag7_gate(" TSLA ", 1), False)

print("\n── the kill switch ──")
config.MAG7_GOLDEN_ONLY = False
check("disabled: AAPL spike passes", config.passes_mag7_gate("AAPL"), True)
check("disabled: AAPL small UOA passes", config.passes_mag7_gate("AAPL", 1), True)
config.MAG7_GOLDEN_ONLY = True

print("\n── spikes switched back off ──")
config.MAG7_SPIKES = False
check("MAG7_SPIKES off: AAPL spike blocked", config.passes_mag7_gate("AAPL"), False)
check("MAG7_SPIKES off: AAPL GOLDEN UOA still passes", config.passes_mag7_gate("AAPL", GOLD), True)
check("MAG7_SPIKES off: AMD spike passes", config.passes_mag7_gate("AMD"), True)
config.MAG7_SPIKES = True

# ── route 1 + 2: does anything actually reach Discord? ──────────────────────
posted: list[str] = []


class _FakeResp:
    status_code = 204
    text = ""

    @staticmethod
    def json():
        return {"id": "1"}


class _FakeClient:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, json=None, **kw):
        posted.append(json.get("content", "")[:60])
        return _FakeResp()


notify.httpx = types.SimpleNamespace(AsyncClient=lambda **kw: _FakeClient())
config.DISCORD_WEBHOOK_URL = "https://example.invalid/webhook"
notify._schedule_contract = lambda *a, **k: None  # skip the Tradier lookup
config.COMBO_ENABLED = False


def spike(ticker):
    import datetime
    return notify.Signal(
        ticker=ticker, bar_time_et=datetime.datetime(2026, 7, 30, 10, 0), close=100.0,
        pct_move=5.0, rvol=8.0, zscore=5.0, range_atr_ratio=2.0, day_pct=6.0,
        roc_pct=4.0, direction="up", bias="continuation", alert_type="pop",
        reasons=["test"],
    )


def uoa(ticker, premium):
    return notify.UOASignal(
        ticker=ticker, contract=f"{ticker} 100C", strike=100.0, is_call=True,
        volume=20000, open_interest=1000, vol_oi_ratio=20.0, premium=premium,
        expiration="2026-08-21", underlying=95.0,
        chain_call_prem=premium, chain_put_prem=0.0,
    )


print("\n── route 1: spike alerts ──")
for t, want_sent in [("AAPL", 1), ("TSLA", 1), ("AMD", 1)]:
    posted.clear()
    asyncio.run(notify.send(spike(t)))
    check(f"{t} spike posts", len(posted), want_sent)

print("\n── route 2: UOA alerts ──")
for t, prem, want_sent in [
    ("AAPL", GOLD - 1, 0),
    ("AAPL", GOLD, 1),
    ("NVDA", GOLD * 3, 1),
    ("META", 1_000_000, 0),
    ("AMD", 1_000_000, 1),
]:
    posted.clear()
    asyncio.run(notify.send_uoa(uoa(t, prem)))
    check(f"{t} UOA ${prem:,.0f} posts", len(posted), want_sent)

print("\n── route 3: the daily recap ledger ──")
ledger: dict = {}
for sig in [uoa("AAPL", 5_000_000), uoa("TSLA", GOLD + 1), uoa("AMD", 2_000_000)]:
    if not config.passes_mag7_gate(sig.ticker, sig.premium):
        continue
    ledger[sig.contract] = sig
names = sorted({s.ticker for s in ledger.values()})
check("sub-GOLDEN Mag 7 kept out of the recap", "AAPL" in names, False)
check("GOLDEN Mag 7 kept in the recap", "TSLA" in names, True)
check("non-Mag 7 kept in the recap", "AMD" in names, True)

print()
if fails:
    print(f"{len(fails)} FAILED: {fails}")
    raise SystemExit(1)
print("ALL PASS")
