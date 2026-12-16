import unittest
from unittest import mock

import numpy as np
import pandas as pd

import backtest


class FakeDb:
    """In-memory stand-in for src.db: just enough for backtest.run_period."""

    def __init__(self):
        self.trades = []
        self.snapshots = {}

    def insert_trade(self, ticker, date, action, price, shares, signal_value, source):
        self.trades.append({
            "id": len(self.trades) + 1, "ticker": ticker, "date": pd.Timestamp(date),
            "action": action, "price": price, "shares": shares,
            "signal_value": signal_value, "source": source,
        })

    def get_trades(self, source):
        rows = [t for t in self.trades if t["source"] == source]
        return pd.DataFrame(rows, columns=[
            "id", "ticker", "date", "action", "price", "shares", "signal_value", "source",
        ])

    def upsert_snapshot(self, date, source, total_value, cash, holdings):
        self.snapshots[(date, source)] = total_value

    def insert_signals(self, rows):
        return len(list(rows))

    def clear_backtest_results(self):
        self.trades = [t for t in self.trades if t["source"] != "backtest"]
        self.snapshots = {k: v for k, v in self.snapshots.items() if k[1] != "backtest"}


def _synthetic_prices():
    """Three tickers trending at different speeds, with 13+ months of warm-up."""
    index = pd.bdate_range("2019-01-01", "2020-06-30")
    days = np.arange(len(index))
    return pd.DataFrame(
        {
            "AAA": 100 * (1.0010 ** days),
            "BBB": 100 * (1.0005 ** days),
            "CCC": 100 * (0.9998 ** days),
        },
        index=index,
    )


class RunPeriodTest(unittest.TestCase):
    def setUp(self):
        self.fake_db = FakeDb()
        self.prices = _synthetic_prices()
        self.reported_trades = []
        patches = [
            mock.patch.object(backtest, "db", self.fake_db),
            mock.patch.object(backtest, "get_sp500_at", return_value=set(self.prices.columns)),
            mock.patch.object(backtest, "TOP_N", 2),
            mock.patch.object(
                backtest.metrics, "print_metrics",
                side_effect=lambda equity, trades, label: self.reported_trades.append(trades),
            ),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_overlapping_runs_do_not_double_count_trades(self):
        # Arrange: a sub-window, then a longer window covering the same dates
        # (the shape of "Window A" followed by "Full sample" in main()).
        backtest.run_period(self.prices, "2020-02-01", "2020-04-30", "sub-window")
        single_run_count = len(self.reported_trades[0])

        # Act
        backtest.run_period(self.prices, "2020-02-01", "2020-06-30", "full window")

        # Assert: each trade appears once in the metrics input...
        full_trades = self.reported_trades[1]
        keys = full_trades[["date", "ticker", "action"]].apply(tuple, axis=1)
        self.assertFalse(keys.duplicated().any(), "trades from the earlier run leaked in")
        # ...and the stored trades are only those of the latest run.
        self.assertEqual(len(self.fake_db.trades), len(full_trades))
        self.assertGreater(len(full_trades), single_run_count)

    def test_holding_that_stops_trading_is_cashed_out_at_last_price(self):
        # Arrange: DDD is the strongest trend, so it gets bought, then its
        # prices stop mid-March (e.g. acquired) while it is still held.
        days = np.arange(len(self.prices))
        last_trade_day = pd.Timestamp("2020-03-13")
        self.prices["DDD"] = 100 * (1.0020 ** days)
        self.prices.loc[self.prices.index > last_trade_day, "DDD"] = np.nan
        last_price = float(self.prices.at[last_trade_day, "DDD"])
        backtest.get_sp500_at.return_value = set(self.prices.columns)

        # Act
        equity = backtest.run_period(self.prices, "2020-02-01", "2020-06-30", "delisting")

        # Assert: equity never turns NaN...
        self.assertFalse(equity.isna().any(), "a stale holding poisoned the equity curve")
        # ...DDD is sold at its last price on the next rebalance, never rebought.
        ddd = self.reported_trades[0].query("ticker == 'DDD'")
        exit_trade = ddd[ddd["date"] == pd.Timestamp("2020-04-01")]
        self.assertEqual(list(exit_trade["action"]), ["sell"])
        self.assertAlmostEqual(float(exit_trade["price"].iloc[0]), last_price)
        self.assertTrue((ddd[ddd["date"] > last_trade_day]["action"] == "sell").all())

    def test_run_period_records_trades_on_rebalance_dates(self):
        backtest.run_period(self.prices, "2020-02-01", "2020-04-30", "sub-window")

        trade_dates = set(self.reported_trades[0]["date"])

        self.assertEqual(trade_dates, {
            pd.Timestamp("2020-02-03"), pd.Timestamp("2020-03-02"), pd.Timestamp("2020-04-01"),
        })


class TrendFilterTest(unittest.TestCase):
    """run_period with the SPY trend filter switched on."""

    def setUp(self):
        self.fake_db = FakeDb()
        self.prices = _synthetic_prices()
        eligible = set(self.prices.columns)  # SPY is the benchmark, never a pick
        patches = [
            mock.patch.object(backtest, "db", self.fake_db),
            mock.patch.object(backtest, "get_sp500_at", return_value=eligible),
            mock.patch.object(backtest, "TOP_N", 2),
            mock.patch.object(backtest, "TREND_FILTER", True),
            mock.patch.object(backtest.metrics, "print_metrics"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def _set_spy(self, daily_growth):
        days = np.arange(len(self.prices))
        self.prices["SPY"] = 100 * (daily_growth ** days)

    def test_holds_cash_when_spy_is_below_its_trend(self):
        # Arrange: SPY falls steadily, so it is below its 10-month average.
        self._set_spy(0.999)

        # Act
        equity = backtest.run_period(self.prices, "2020-02-01", "2020-04-30", "filtered")

        # Assert: nothing is bought and the portfolio stays in cash.
        self.assertEqual(self.fake_db.trades, [])
        self.assertTrue((equity == backtest.INITIAL_CASH).all())

    def test_invests_normally_when_spy_is_above_its_trend(self):
        # Arrange: SPY rises steadily, so the filter should not interfere.
        self._set_spy(1.001)

        # Act
        backtest.run_period(self.prices, "2020-02-01", "2020-04-30", "filtered")

        # Assert: the two strongest trends are bought on the first rebalance.
        first_buys = {
            t["ticker"] for t in self.fake_db.trades
            if t["date"] == pd.Timestamp("2020-02-03") and t["action"] == "buy"
        }
        self.assertEqual(first_buys, {"AAA", "BBB"})


class WindowCoverageTest(unittest.TestCase):
    """window_coverage: can the DB's price history support a backtest window?"""

    def test_none_when_prices_start_after_the_window(self):
        index = pd.bdate_range("2018-12-03", "2024-12-31")
        self.assertEqual(backtest.window_coverage(index, "2015-01-01"), "none")

    def test_partial_when_first_rebalance_lacks_full_lookback(self):
        # Jan 2020 needs prices from 13 months earlier (Dec 2018); 2018-12-03
        # is two days too late, so the first rebalance can't be scored.
        index = pd.bdate_range("2018-12-03", "2024-12-31")
        self.assertEqual(backtest.window_coverage(index, "2020-01-01"), "partial")

    def test_full_when_lookback_is_available(self):
        # The first real rebalance is 2015-01-02 (Jan 1 is a market holiday),
        # which needs a price on or before 2013-12-02: just covered.
        index = pd.bdate_range("2013-12-02", "2024-12-31")
        index = index[index != pd.Timestamp("2015-01-01")]
        self.assertEqual(backtest.window_coverage(index, "2015-01-01"), "full")


class MembershipCoverageTest(unittest.TestCase):
    def test_share_of_index_members_with_a_price_each_date(self):
        # Arrange: four index members, but only AAA and BBB have prices,
        # and BBB's price is missing on the second date.
        dates = pd.to_datetime(["2020-01-02", "2020-02-03"])
        prices = pd.DataFrame({"AAA": [1.0, 1.0], "BBB": [1.0, np.nan]}, index=dates)
        members = {"AAA", "BBB", "CCC", "DDD"}

        # Act
        with mock.patch.object(backtest, "get_sp500_at", return_value=members):
            coverage = backtest.membership_coverage(prices, dates)

        # Assert
        self.assertEqual(coverage.tolist(), [0.5, 0.25])


if __name__ == "__main__":
    unittest.main()
