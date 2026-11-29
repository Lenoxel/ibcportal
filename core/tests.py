from datetime import date

from django.test import SimpleTestCase

from .admin import HasCommemorativeDateFilter


class CommemorativeDateFilterTests(SimpleTestCase):
    def test_week_matching_handles_month_and_year_boundaries(self):
        today = date(2026, 1, 1)

        self.assertTrue(
            HasCommemorativeDateFilter.date_matches_filter(
                date(1990, 12, 31), "this_week", today
            )
        )
        self.assertTrue(
            HasCommemorativeDateFilter.date_matches_filter(
                date(2000, 1, 4), "this_week", today
            )
        )
        self.assertFalse(
            HasCommemorativeDateFilter.date_matches_filter(
                date(2000, 1, 5), "this_week", today
            )
        )

    def test_month_matching_uses_month_and_ignores_year(self):
        self.assertTrue(
            HasCommemorativeDateFilter.date_matches_filter(
                date(1990, 11, 15), "this_month", date(2026, 11, 1)
            )
        )
        self.assertFalse(
            HasCommemorativeDateFilter.date_matches_filter(
                date(2026, 12, 1), "this_month", date(2026, 11, 1)
            )
        )

    def test_unselected_filter_does_not_match(self):
        self.assertFalse(
            HasCommemorativeDateFilter.date_matches_filter(
                date(2026, 11, 15), None, date(2026, 11, 1)
            )
        )
