"""Unit tests for the access rules - no hardware needed.

Run from the project root:   python -m unittest discover tests -v
"""
import unittest
from datetime import datetime

from smartdoorlock import access

# Reference dates: 2026-12-04 is a Friday, 2026-12-05 a Saturday, 2026-12-07 a Monday.
MONDAY_10H = datetime(2026, 12, 7, 10, 0)
MONDAY_13H = datetime(2026, 12, 7, 13, 0)
FRIDAY_23H30 = datetime(2026, 12, 4, 23, 30)
SATURDAY_05H = datetime(2026, 12, 5, 5, 0)
SATURDAY_23H30 = datetime(2026, 12, 5, 23, 30)

WEEKDAY_MORNING = {"days": [0, 1, 2, 3, 4], "start": "09:00", "end": "12:00"}
FRIDAY_NIGHT = {"days": [4], "start": "23:00", "end": "06:00"}


def card(role="user", active=1):
    return {"name": "Test", "role": role, "active": active}


class TestPeriods(unittest.TestCase):
    def test_inside_simple_period(self):
        self.assertTrue(access.in_period(WEEKDAY_MORNING, MONDAY_10H))

    def test_outside_simple_period(self):
        self.assertFalse(access.in_period(WEEKDAY_MORNING, MONDAY_13H))

    def test_night_period_evening_part(self):
        self.assertTrue(access.in_period(FRIDAY_NIGHT, FRIDAY_23H30))

    def test_night_period_continues_after_midnight(self):
        self.assertTrue(access.in_period(FRIDAY_NIGHT, SATURDAY_05H))

    def test_night_period_not_on_other_days(self):
        self.assertFalse(access.in_period(FRIDAY_NIGHT, SATURDAY_23H30))

    def test_free_access_with_custom_periods(self):
        self.assertTrue(access.is_free_access(MONDAY_10H, [WEEKDAY_MORNING]))
        self.assertFalse(access.is_free_access(MONDAY_10H, []))


class TestBadges(unittest.TestCase):
    def test_unknown_badge_is_denied(self):
        decision = access.check_badge(None, MONDAY_10H, lockdown=False)
        self.assertEqual(decision, access.Decision(False, "unknown"))

    def test_disabled_badge_is_denied(self):
        decision = access.check_badge(card(active=0), MONDAY_10H, lockdown=False)
        self.assertEqual(decision.reason, "disabled")

    def test_known_badge_is_allowed(self):
        self.assertTrue(access.check_badge(card(), MONDAY_10H, lockdown=False).allowed)

    def test_user_denied_during_lockdown(self):
        decision = access.check_badge(card(), MONDAY_10H, lockdown=True)
        self.assertEqual(decision, access.Decision(False, "lockdown"))

    def test_admin_allowed_during_lockdown(self):
        self.assertTrue(access.check_badge(card("admin"), MONDAY_10H, lockdown=True).allowed)


if __name__ == "__main__":
    unittest.main()
