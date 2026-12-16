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


if __name__ == "__main__":
    unittest.main()
