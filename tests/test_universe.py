import unittest
from unittest import mock

import pandas as pd

from src import universe


def _changes(rows):
    """Build a change log in the same shape as data/sp500_changes.csv."""
    return pd.DataFrame(
        [(pd.Timestamp(d), added, removed) for d, added, removed in rows],
        columns=["date", "added_ticker", "removed_ticker"],
    )


class GetSp500AtTest(unittest.TestCase):
    def _members_at(self, target_date, current, change_rows):
        with mock.patch.object(universe, "get_sp500", return_value=list(current)), \
             mock.patch.object(universe, "get_sp500_changes", return_value=_changes(change_rows)):
            return universe.get_sp500_at(target_date)

    def test_ticker_added_after_target_is_not_a_member(self):
        members = self._members_at("2020-01-01", ["AAA", "NEW"], [
            ("2021-06-01", "NEW", "OLD"),
        ])

        self.assertEqual(members, {"AAA", "OLD"})

    def test_ticker_added_then_removed_after_target_is_not_a_member(self):
        # Joined in 2021, left in 2023, so it was NOT in the index in 2020.
        # This is the look-ahead case: replaying the log oldest-first wrongly
        # puts it back in.
        members = self._members_at("2020-01-01", ["AAA"], [
            ("2021-12-20", "SEDG", "XXX"),
            ("2023-12-18", "YYY", "SEDG"),
        ])

        self.assertNotIn("SEDG", members)
        self.assertEqual(members, {"AAA", "XXX"})

    def test_ticker_removed_then_readded_after_target_is_a_member(self):
        # In the index in 2008, dropped in 2013, re-added in 2017.
        members = self._members_at("2008-01-01", ["AMD"], [
            ("2013-09-20", "FILL", "AMD"),
            ("2017-03-20", "AMD", "FILL"),
        ])

        self.assertEqual(members, {"AMD"})

    def test_ticker_removed_then_readded_is_not_a_member_between(self):
        members = self._members_at("2015-01-01", ["AMD"], [
            ("2013-09-20", "FILL", "AMD"),
            ("2017-03-20", "AMD", "FILL"),
        ])

        self.assertEqual(members, {"FILL"})

    def test_change_effective_on_target_date_is_already_applied(self):
        members = self._members_at("2021-06-01", ["AAA", "NEW"], [
            ("2021-06-01", "NEW", "OLD"),
        ])

        self.assertEqual(members, {"AAA", "NEW"})

    def test_result_does_not_depend_on_change_log_row_order(self):
        rows = [
            ("2021-12-20", "SEDG", "XXX"),
            ("2023-12-18", "YYY", "SEDG"),
        ]
        current = ["AAA", "YYY"]

        forward = self._members_at("2020-01-01", current, rows)
        reverse = self._members_at("2020-01-01", current, list(reversed(rows)))

        self.assertEqual(forward, reverse)


if __name__ == "__main__":
    unittest.main()
