"""US equity market hours — the single source of truth for "is the tape live?".

The scanner runs as a long-lived worker, so every loop gates on these helpers
instead of a bare clock comparison. Two things this module exists to prevent:

- Scanning on days the market never opened (weekends, holidays). A time-of-day
  check alone passes at 10:00 on a Saturday.
- Scanning past an early close, where the feed goes quiet but the clock says
  the session is still running.

Holidays are computed rather than tabulated so the calendar cannot silently
expire. Rules follow the NYSE/Nasdaq schedule.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache

import pytz
from dateutil.easter import easter

ET = pytz.timezone("America/New_York")

REGULAR_OPEN = (9, 30)
REGULAR_CLOSE = (16, 0)
EARLY_CLOSE = (13, 0)


def _minutes(hm: tuple[int, int]) -> int:
    return hm[0] * 60 + hm[1]


def minute_of_day(dt: datetime) -> int:
    """Minutes since midnight ET."""
    return dt.hour * 60 + dt.minute


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The nth given weekday (Mon=0) of a month — e.g. 3rd Monday of January."""
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    """The last given weekday (Mon=0) of a month — e.g. last Monday of May."""
    last = date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _observed(d: date) -> date:
    """Fixed-date holidays: Saturday shifts back to Friday, Sunday forward to Monday."""
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


@lru_cache(maxsize=8)
def holidays(year: int) -> frozenset[date]:
    """Full-day NYSE/Nasdaq closures in a calendar year."""
    days = {
        _nth_weekday(year, 1, 0, 3),    # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),    # Washington's Birthday
        easter(year) - timedelta(days=2),  # Good Friday
        _last_weekday(year, 5, 0),      # Memorial Day
        _observed(date(year, 7, 4)),    # Independence Day
        _nth_weekday(year, 9, 0, 1),    # Labor Day
        _nth_weekday(year, 11, 3, 4),   # Thanksgiving
        _observed(date(year, 12, 25)),  # Christmas
    }

    # New Year's Day shifts forward off a Sunday, but a Saturday New Year's is
    # NOT observed on the preceding Friday — the exchange trades Dec 31.
    jan1 = date(year, 1, 1)
    if jan1.weekday() != 5:
        days.add(_observed(jan1))

    # Juneteenth became an exchange holiday in 2022.
    if year >= 2022:
        days.add(_observed(date(year, 6, 19)))

    return frozenset(days)


@lru_cache(maxsize=8)
def early_closes(year: int) -> frozenset[date]:
    """Days the market closes at 13:00 ET."""
    days = {_nth_weekday(year, 11, 3, 4) + timedelta(days=1)}  # day after Thanksgiving

    # The eve of Independence Day and of Christmas closes early only when the
    # holiday itself lands Tue–Fri; otherwise the eve is a weekend or is itself
    # the observed holiday.
    if date(year, 7, 4).weekday() in (1, 2, 3, 4):
        days.add(date(year, 7, 3))
    if date(year, 12, 25).weekday() in (1, 2, 3, 4):
        days.add(date(year, 12, 24))

    return frozenset(days - holidays(year))


def is_trading_day(d: date) -> bool:
    """Mon–Fri and not a holiday."""
    return d.weekday() < 5 and d not in holidays(d.year)


def close_minutes(d: date) -> int:
    """Session close for a date, as minutes past ET midnight."""
    return _minutes(EARLY_CLOSE if d in early_closes(d.year) else REGULAR_CLOSE)


def market_open_now(now_et: datetime) -> bool:
    """Regular session, no skip margins — what the UOA scan wants."""
    if not is_trading_day(now_et.date()):
        return False
    return _minutes(REGULAR_OPEN) <= minute_of_day(now_et) < close_minutes(now_et.date())


def in_active_window(now_et: datetime, skip_first: int = 0, skip_last: int = 0) -> bool:
    """Regular session trimmed by the configured open/close margins."""
    if not is_trading_day(now_et.date()):
        return False
    day = now_et.date()
    return (
        _minutes(REGULAR_OPEN) + skip_first
        <= minute_of_day(now_et)
        < close_minutes(day) - skip_last
    )


def next_open(now_et: datetime) -> datetime:
    """The next regular-session open at or after `now_et`."""
    day = now_et.date()
    if is_trading_day(day) and minute_of_day(now_et) < _minutes(REGULAR_OPEN):
        candidate = day
    else:
        candidate = day + timedelta(days=1)
        while not is_trading_day(candidate):
            candidate += timedelta(days=1)
    # Localize rather than replace(tzinfo=…) so the ET offset is the one in
    # effect on that date, not whatever DST offset today happens to have.
    return ET.localize(datetime(candidate.year, candidate.month, candidate.day,
                                REGULAR_OPEN[0], REGULAR_OPEN[1]))


def seconds_until_next_open(now_et: datetime, cap: float = 3600.0) -> float:
    """How long to idle before the next open, capped so a loop still breathes."""
    delta = (next_open(now_et) - now_et).total_seconds()
    return max(30.0, min(delta, cap))
