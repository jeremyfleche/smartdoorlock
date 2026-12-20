"""Access rules: decide whether a badge may open the door.

This module contains only pure logic (no hardware, no database), so it can
be tested on any computer:  python -m unittest discover tests
"""
from dataclasses import dataclass
from datetime import datetime, time


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str          # short text, shown on the screen and stored in the log


def _parse(hhmm: str) -> time:
    hours, minutes = map(int, hhmm.split(":"))
    return time(hours, minutes)


def in_period(period: dict, now: datetime) -> bool:
    """True if `now` falls inside a period {"days": [...], "start": "HH:MM", "end": "HH:MM"}."""
    start, end = _parse(period["start"]), _parse(period["end"])
    current = now.time()
    if start <= end:                                   # e.g. 09:00 -> 12:00
        return now.weekday() in period["days"] and start <= current < end
    # Period crossing midnight, e.g. 23:00 -> 06:00
    if current >= start:                               # evening part: same day
        return now.weekday() in period["days"]
    if current < end:                                  # morning part: started the day before
        return (now.weekday() - 1) % 7 in period["days"]
    return False


def is_free_access(now: datetime, periods) -> bool:
    """periods: list of free-access periods (from the database)."""
    return any(in_period(p, now) for p in periods)


def is_lockdown(now: datetime, periods) -> bool:
    """periods: list of lockdown periods (from the database)."""
    return any(in_period(p, now) for p in periods)


def check_badge(card, now: datetime, lockdown: bool) -> Decision:
    """Decide for a badge.

    card: database row with "name", "role" and "active", or None if the
          badge is unknown.
    lockdown: True if a lockdown period is active right now.
    """
    if card is None:
        return Decision(False, "unknown")
    if not card["active"]:
        return Decision(False, "disabled")
    if lockdown and card["role"] != "admin":
        return Decision(False, "lockdown")
    return Decision(True, "badge")
