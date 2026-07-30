"""Calendar checks for market_hours — run with `python test_market_hours.py`.

Dates are real NYSE sessions/closures, so a regression here means the scanner
would wake up on a day the tape never opened.
"""
from datetime import date, datetime

from market_hours import (
    ET,
    close_minutes,
    early_closes,
    holidays,
    in_active_window,
    is_trading_day,
    market_open_now,
    next_open,
)

fails = []


def check(label, got, want):
    if got != want:
        fails.append(f"{label}: got {got!r}, want {want!r}")
        print(f"FAIL  {label}: got {got!r}, want {want!r}")
    else:
        print(f"pass  {label}")


def et(y, m, d, hh, mm):
    return ET.localize(datetime(y, m, d, hh, mm))


print("── the reported bug: weekend scanning ──")
# Sat 2026-08-01 / Sun 2026-08-02 at mid-session times.
check("Sat 10:00 in_active_window", in_active_window(et(2026, 8, 1, 10, 0), 5, 5), False)
check("Sun 14:00 in_active_window", in_active_window(et(2026, 8, 2, 14, 0), 5, 5), False)
check("Sat 10:00 market_open_now", market_open_now(et(2026, 8, 1, 10, 0)), False)
check("Mon 10:00 in_active_window", in_active_window(et(2026, 8, 3, 10, 0), 5, 5), True)

print("\n── 2026 full-day holidays ──")
h26 = holidays(2026)
expected_2026 = {
    "New Year's Day": date(2026, 1, 1),      # Thursday
    "MLK": date(2026, 1, 19),               # 3rd Mon
    "Washington": date(2026, 2, 16),        # 3rd Mon
    "Good Friday": date(2026, 4, 3),        # Easter Apr 5
    "Memorial": date(2026, 5, 25),          # last Mon
    "Juneteenth": date(2026, 6, 19),        # Friday
    "Independence": date(2026, 7, 3),       # Jul 4 is Sat -> observed Fri
    "Labor": date(2026, 9, 7),              # 1st Mon
    "Thanksgiving": date(2026, 11, 26),     # 4th Thu
    "Christmas": date(2026, 12, 25),        # Friday
}
for name, d in expected_2026.items():
    check(f"2026 {name} {d}", d in h26, True)
check("2026 holiday count", len(h26), 10)

print("\n── holidays are closed, and a normal day is open ──")
for name, d in expected_2026.items():
    check(f"is_trading_day {name}", is_trading_day(d), False)
check("is_trading_day Tue 2026-08-04", is_trading_day(date(2026, 8, 4)), True)
check("Christmas 11:00 not active", in_active_window(et(2026, 12, 25, 11, 0), 5, 5), False)

print("\n── 2025 spot checks (different weekday alignment) ──")
h25 = holidays(2025)
for name, d in {
    "New Year's": date(2025, 1, 1),
    "Good Friday": date(2025, 4, 18),   # Easter Apr 20
    "Juneteenth": date(2025, 6, 19),
    "Independence": date(2025, 7, 4),   # Friday
    "Thanksgiving": date(2025, 11, 27),
    "Christmas": date(2025, 12, 25),
}.items():
    check(f"2025 {name} {d}", d in h25, True)

print("\n── Saturday New Year's is NOT observed on the prior Friday ──")
# Jan 1 2022 was a Saturday; NYSE traded Fri Dec 31 2021.
check("2022 has no Jan-1 closure", date(2022, 1, 1) in holidays(2022), False)
check("Dec 31 2021 traded", is_trading_day(date(2021, 12, 31)), True)
# Jan 1 2023 was a Sunday -> observed Mon Jan 2 2023.
check("2023 observes Mon Jan 2", date(2023, 1, 2) in holidays(2023), True)

print("\n── Juneteenth only from 2022 ──")
check("2021 no Juneteenth", date(2021, 6, 18) in holidays(2021), False)
check("2022 has Juneteenth (Mon 20th)", date(2022, 6, 20) in holidays(2022), True)

print("\n── early closes (13:00 ET) ──")
# 2026: day after Thanksgiving Nov 27. Jul 4 is Sat so no Jul 3 early close
# (Jul 3 is the holiday). Dec 25 is Fri, so Dec 24 (Thu) closes early.
ec26 = early_closes(2026)
check("2026 day after Thanksgiving", date(2026, 11, 27) in ec26, True)
check("2026 Christmas Eve", date(2026, 12, 24) in ec26, True)
check("2026 no Jul 3 early close", date(2026, 7, 3) in ec26, False)
check("close_minutes Nov 27 2026 == 13:00", close_minutes(date(2026, 11, 27)), 13 * 60)
check("close_minutes normal day == 16:00", close_minutes(date(2026, 8, 4)), 16 * 60)
# 2025: Jul 4 Friday -> Jul 3 Thursday closes early.
check("2025 Jul 3 early close", date(2025, 7, 3) in early_closes(2025), True)

print("\n── the session really ends at an early close ──")
check("Nov 27 2026 12:30 active", in_active_window(et(2026, 11, 27, 12, 30), 5, 5), True)
check("Nov 27 2026 13:00 closed", in_active_window(et(2026, 11, 27, 13, 0), 5, 5), False)
check("Nov 27 2026 14:30 closed", in_active_window(et(2026, 11, 27, 14, 30), 5, 5), False)
check("Nov 27 2026 12:56 closed (skip_last=5)", in_active_window(et(2026, 11, 27, 12, 56), 5, 5), False)

print("\n── skip margins at the open/close ──")
check("Mon 09:34 closed (skip_first=5)", in_active_window(et(2026, 8, 3, 9, 34), 5, 5), False)
check("Mon 09:35 open", in_active_window(et(2026, 8, 3, 9, 35), 5, 5), True)
check("Mon 15:54 open", in_active_window(et(2026, 8, 3, 15, 54), 5, 5), True)
check("Mon 15:55 closed (skip_last=5)", in_active_window(et(2026, 8, 3, 15, 55), 5, 5), False)
check("Mon 09:30 market_open_now", market_open_now(et(2026, 8, 3, 9, 30)), True)
check("Mon 16:00 market_open_now", market_open_now(et(2026, 8, 3, 16, 0)), False)

print("\n── next_open skips weekends and holidays ──")
# Friday 2026-07-31 after the close -> Monday Aug 3.
check("Fri 17:00 -> Mon Aug 3", next_open(et(2026, 7, 31, 17, 0)).date(), date(2026, 8, 3))
# Saturday -> Monday.
check("Sat -> Mon Aug 3", next_open(et(2026, 8, 1, 12, 0)).date(), date(2026, 8, 3))
# Before the open on a trading day -> same day.
check("Mon 08:00 -> same day", next_open(et(2026, 8, 3, 8, 0)).date(), date(2026, 8, 3))
# Thu Nov 26 2026 is Thanksgiving -> next open Fri Nov 27.
check("Wed Nov 25 18:00 -> Fri Nov 27", next_open(et(2026, 11, 25, 18, 0)).date(), date(2026, 11, 27))
# Christmas Fri Dec 25 2026 -> Mon Dec 28.
check("Thu Dec 24 14:00 -> Mon Dec 28", next_open(et(2026, 12, 24, 14, 0)).date(), date(2026, 12, 28))
check("next_open lands at 09:30", next_open(et(2026, 8, 1, 12, 0)).strftime("%H:%M"), "09:30")

print("\n── DST: the offset belongs to the target date, not today ──")
# From EST (January) to a target still in EST.
check("Jan next_open offset", next_open(et(2026, 1, 5, 8, 0)).utcoffset().total_seconds() / 3600, -5.0)
# From EDT (July) to a target in EDT.
check("Jul next_open offset", next_open(et(2026, 7, 6, 8, 0)).utcoffset().total_seconds() / 3600, -4.0)
# Crossing the spring-forward boundary: Fri Mar 6 2026 evening -> Mon Mar 9 (EDT).
check("cross into EDT", next_open(et(2026, 3, 6, 18, 0)).utcoffset().total_seconds() / 3600, -4.0)

print()
if fails:
    print(f"{len(fails)} FAILED")
    for f in fails:
        print("  -", f)
    raise SystemExit(1)
print("ALL PASS")
