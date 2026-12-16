"""Unit tests for src/signals.py — momentum, ranking, and rebalance dates."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from src.signals import (
    compute_momentum,
    is_rebalance_day,
    market_trend_is_up,
    month_start_rebalance_dates,
    rank_and_select,
)


# ---------------------------------------------------------------------------
# compute_momentum
# ---------------------------------------------------------------------------

def test_compute_momentum_basic():
    """12-1 momentum for two tickers with known prices at exactly the right
    asof anchor points.

    Index (month-end snapshots):
        2020-01-31, 2020-06-30, 2020-12-31, 2021-01-31, 2021-06-30, 2021-07-31
    as_of = 2021-08-15
      → skip_target = 2021-07-15   → index.asof → 2021-06-30
      → look_target = 2020-07-15   → index.asof → 2020-06-30

    By hand:
      AAPL  = 150 / 100 - 1 = 0.5
      MSFT  = 240 / 200 - 1 = 0.2
    """
    dates = pd.DatetimeIndex([
        "2020-01-31", "2020-06-30", "2020-12-31",
        "2021-01-31", "2021-06-30", "2021-07-31",
    ])
    prices = pd.DataFrame(
        {
            "AAPL": [50.0, 100.0, 120.0, 125.0, 150.0, 160.0],
            "MSFT": [150.0, 200.0, 210.0, 220.0, 240.0, 250.0],
        },
        index=dates,
    )

    result = compute_momentum(prices, as_of="2021-08-15")

    assert isinstance(result, pd.Series)
    assert result["AAPL"] == pytest.approx(0.5)
    assert result["MSFT"] == pytest.approx(0.2)


def test_compute_momentum_missing_tail():
    """When the lookback target falls before the first available date,
    asof returns NaN and the function should return an empty Series."""
    dates = pd.DatetimeIndex(["2021-01-31", "2021-06-30", "2021-07-31"])
    prices = pd.DataFrame(
        {"TICK": [100.0, 150.0, 160.0]},
        index=dates,
    )
    result = compute_momentum(prices, as_of="2021-08-15")
    assert len(result) == 0


# ---------------------------------------------------------------------------
# rank_and_select
# ---------------------------------------------------------------------------

def test_rank_and_select_basic():
    """Returns top 3 tickers by score, sorted descending, and skips NaN."""
    scores = pd.Series(
        {"A": 0.1, "B": 0.5, "C": -0.1, "D": 0.3},
        name="momentum",
    )
    result = rank_and_select(scores, top_n=3)
    assert result == ["B", "D", "A"]


def test_rank_and_select_with_nan():
    """NaN scores are dropped before ranking; they never appear in output."""
    scores = pd.Series(
        {"X": 0.2, "Y": np.nan, "Z": 0.8, "W": np.nan},
    )
    result = rank_and_select(scores, top_n=2)
    assert result == ["Z", "X"]
    assert "Y" not in result
    assert "W" not in result


def test_rank_and_select_top_n_larger_than_available():
    """When top_n exceeds the number of valid scores, all are returned."""
    scores = pd.Series({"P": 0.4, "Q": 0.6})
    result = rank_and_select(scores, top_n=5)
    assert result == ["Q", "P"]


def test_rank_and_select_all_nan():
    """All-NaN input returns an empty list."""
    scores = pd.Series({"A": np.nan, "B": np.nan})
    result = rank_and_select(scores, top_n=3)
    assert result == []


# ---------------------------------------------------------------------------
# month_start_rebalance_dates
# ---------------------------------------------------------------------------

def test_month_start_rebalance_dates():
    """First trading day of each month in [2020-01-15, 2020-03-15].

    Index = business days Jan–Mar 2020.
    Jan starts on 2020-01-15 (the first business day ≥ start),
    Feb starts on 2020-02-03 (first Mon–Fri day in Feb),
    Mar starts on 2020-03-02 (first Mon–Fri day in Mar).
    """
    index = pd.bdate_range("2020-01-01", "2020-03-31")
    result = month_start_rebalance_dates(index, start="2020-01-15", end="2020-03-15")

    expected = [
        pd.Timestamp("2020-01-15"),
        pd.Timestamp("2020-02-03"),
        pd.Timestamp("2020-03-02"),
    ]
    assert result == expected


def test_month_start_rebalance_dates_empty_range():
    """Empty range (start after end) returns an empty list."""
    index = pd.bdate_range("2020-01-01", "2020-03-31")
    result = month_start_rebalance_dates(index, start="2020-03-15", end="2020-01-15")
    assert result == []


def test_month_start_rebalance_dates_no_dates_in_range():
    """When no index entries fall in [start, end], result is empty."""
    index = pd.bdate_range("2020-01-01", "2020-01-31")
    result = month_start_rebalance_dates(index, start="2020-02-01", end="2020-02-28")
    assert result == []


# ---------------------------------------------------------------------------
# is_rebalance_day
# ---------------------------------------------------------------------------

def test_is_rebalance_day_true_on_first_trading_day_of_month():
    """2020-02-03 (Mon) is February's first trading day."""
    index = pd.bdate_range("2020-01-01", "2020-02-29")
    assert is_rebalance_day(index, "2020-02-03")


def test_is_rebalance_day_false_later_in_month():
    """Regression: live.py used to treat every run's date as a rebalance day."""
    index = pd.bdate_range("2020-01-01", "2020-02-29")
    assert not is_rebalance_day(index, "2020-02-04")
    assert not is_rebalance_day(index, "2020-02-28")


def test_is_rebalance_day_false_when_date_not_in_index():
    """A non-trading day (Saturday 2020-02-01) is never a rebalance day."""
    index = pd.bdate_range("2020-01-01", "2020-02-29")
    assert not is_rebalance_day(index, "2020-02-01")


# ---------------------------------------------------------------------------
# market_trend_is_up (10-month moving-average trend filter)
# ---------------------------------------------------------------------------

def _month_end_series(values, start="2019-01-31"):
    """One close per month-end, so each value is one month's close."""
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="ME"))


def test_market_trend_is_up_when_last_close_at_or_above_average():
    benchmark = _month_end_series([100 + i for i in range(12)])
    assert market_trend_is_up(benchmark, "2020-01-02")


def test_market_trend_is_down_when_last_close_below_average():
    benchmark = _month_end_series([200 - 5 * i for i in range(12)])
    assert not market_trend_is_up(benchmark, "2020-01-02")


def test_market_trend_ignores_prices_from_the_current_month():
    """No look-ahead: a crash on the rebalance day itself must not count."""
    benchmark = _month_end_series([100 + i for i in range(12)])
    benchmark.loc[pd.Timestamp("2020-01-02")] = 1.0
    assert market_trend_is_up(benchmark, "2020-01-02")


def test_market_trend_uses_last_close_of_each_month():
    """Daily data: the month's last close counts, not intra-month prices."""
    index = pd.bdate_range("2019-01-01", "2019-12-31")
    benchmark = pd.Series(100.0, index=index)
    # Dec closes far below the average, after trading above it intra-month.
    benchmark.loc["2019-12-02":"2019-12-30"] = 150.0
    benchmark.loc["2019-12-31"] = 50.0
    assert not market_trend_is_up(benchmark, "2020-01-02")


def test_market_trend_defaults_to_up_without_enough_history():
    """Fewer than 10 complete months: stay invested, like the unfiltered strategy."""
    benchmark = _month_end_series([200 - 5 * i for i in range(5)])
    assert market_trend_is_up(benchmark, "2019-07-01")
