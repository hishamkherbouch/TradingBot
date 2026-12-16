# TradingBot Research Report

## 12-1 Equity Momentum Across S&P 500 Constituents (2020–2024)

---

## Research Question

**Does a simple 12-1 momentum strategy applied to S&P 500 stocks generate risk-adjusted returns that meaningfully diverge from a passive SPY buy-and-hold benchmark across different market regimes?**

We test whether ranking stocks by their trailing 12-month return (minus the most recent month) and holding an equal-weight portfolio of the top 5, rebalanced monthly, produces results that are consistent across growth-driven, rate-hike-driven, and trend-driven environments — or whether the apparent edge is concentrated in a single favorable regime.

---

## Data

### Universe
- **Source:** S&P 500 constituents, reconstructed point-in-time by walking the Wikipedia "List of S&P 500 Companies" change log backward from today's membership.
- **Coverage:** Any ticker that was in the S&P 500 at any point between January 2018 and December 2024 is included in the price dataset, even if it has since been removed. This reduces (but does not eliminate) survivorship bias.
- **Eligibility on each rebalance date:** Only stocks actually in the S&P 500 on that date are eligible for selection. Stocks added to the index after a large run-up are excluded from prior rebalance dates.

### Price Data
- **Historical seed:** Yahoo Finance (yfinance), daily OHLCV bars, split and dividend adjusted (total return).
- **Live refresh:** Alpaca Markets historical bars API (IEX feed), all adjustment.
- **Storage:** PostgreSQL `prices` table, keyed on (ticker, date). SQLite fallback supported for lightweight local environments.
- **Period:** The main dataset runs from December 2018 to December 2024. It starts two days too late for the January 2020 rebalance's 13-month lookback, so the strategy holds cash for January 2020. A second dataset, downloaded separately, runs from December 2013 and is used only for the 2015–2019 test (see *Earlier Period and Data Coverage*).
- **Benchmark:** SPY (SPDR S&P 500 ETF Trust), sourced from the same feeds, stored alongside but excluded from the candidate universe.

### S&P 500 Change Log
- Scraped from the "Selected Changes to the List of S&P 500 Components" table on the Wikipedia page.
- Includes addition date, added ticker, removed ticker, and reason for each index change.
- Change log coverage: approximately 2010–present for the table used; adequate for our 2020–2024 backtest window.

---

## Methodology

### Momentum Signal (12-1)

For each eligible stock on a rebalance date *t*:

$$\text{momentum}_{t} = \frac{P_{t-1mo}}{P_{t-13mo}} - 1$$

Where *P* is the adjusted close price, and subscripts denote months lagged from the rebalance date. "1 month" and "13 months" are resolved against the actual trading-day index using `Index.asof()`, so weekends, holidays, and missing bars are handled without distortion.

The 1-month skip (the "-1" in "12-1") removes the short-term reversal component that would otherwise contaminate the signal. Pure 12-month momentum includes that reversal noise; the academic consensus (Jegadeesh & Titman, 1993; Carhart, 1997; Asness, Moskowitz & Pedersen, 2013) supports the exclusion.

### Portfolio Construction

- **Selection:** Top N stocks by momentum score (default N=5).
- **Weighting:** Equal dollar weight (account_value / N per position). Equal-weight is a deliberate choice: the momentum score provides a rank ordering, but the magnitude spread between rank 1 and rank 5 is noisy. Equal-weight is robust to small ranking errors and avoids over-concentrating in the single highest-score name.
- **Rebalancing:** Monthly, on the first trading day of each month (determined from the actual price index, not calendar arithmetic).
- **Delta execution:** Positions held in the top N from one month to the next are *not* sold and rebought. Only the difference between the current portfolio and the new target portfolio is traded. This reduces unnecessary turnover and more accurately models transaction costs.

### Transaction Costs

A flat 5 basis points (0.05%) per side of executed dollar volume is deducted from cash. For a monthly rebalance with typical turnover of 20–30% of portfolio per month, this translates to approximately 60–180 bps of annual drag — consistent with institutional momentum strategy estimates for liquid US large-caps.

Commissions are assumed to be zero (Alpaca paper trading offers zero-commission equity trading). Real institutional commissions are negligible at this scale and would not materially change the results.

### Performance Metrics

| Metric | Formula / Description |
|--------|----------------------|
| **Total return** | (final_value / initial_value) − 1 |
| **CAGR (annualized return)** | (final_value / initial_value)^(252 / trading_days) − 1, geometric annualization assuming ~252 trading days per year |
| **Sharpe ratio** | √252 × mean(daily_excess_returns) / std(daily_excess_returns), with risk-free rate = 0% |
| **Max drawdown** | min(equity / running_max_equity − 1), largest peak-to-trough decline |
| **Win rate** | Fraction of FIFO-paired round-trips with positive PnL |

### Disjoint Regime Windows

To test whether results are consistent or regime-dependent, the backtest is run across three pre-defined windows using identical parameters in each:

1. **2020–2021 (Growth/COVID):** Pandemic crash, stimulus-fueled recovery, growth stock dominance.
2. **2022–2023 (Rate Hike Whipsaw):** Rapid Fed tightening, sector rotation, value-over-growth regime shift.
3. **2024 (Mega-Cap Trend):** Narrow mega-cap leadership, AI-driven tech rally.

A full-sample window (2020–2024) is also reported. No parameter tuning occurs between windows.

### Benchmark

SPY (SPDR S&P 500 ETF) buy-and-hold over each window, normalized to the same $100,000 starting capital. The SPY CAGR is computed using the same annualization formula for an apples-to-apples comparison.

---

## Results

All results use: 12-1 momentum, top-5 stocks, equal-weight portfolio, monthly rebalance, 5 bps slippage per side, point-in-time S&P 500 membership, $100,000 starting capital, no leverage.

| Period | Strategy CAGR | SPY CAGR | Excess Return | Sharpe | Max Drawdown | Win Rate | Round-Trips |
|--------|--------------|----------|---------------|--------|--------------|----------|-------------|
| 2020–2021 | −9.44% | 22.80% | −32.24 pp | −0.02 | −38.83% | 52.83% | 106 |
| 2022–2023 | 11.64% | 1.32% | +10.32 pp | 0.49 | −34.15% | 64.29% | 112 |
| 2024 | 60.66% | 26.16% | +34.50 pp | 1.42 | −25.28% | 66.00% | 50 |
| **Full 2020–2024** | **10.32%** | **14.36%** | **−4.04 pp** | **0.45** | **−38.83%** | **60.28%** | **282** |

For comparison, SPY buy-and-hold over the full 2020–2024 sample had a Sharpe ratio of 0.76 and a max drawdown of −33.79%.

> **Correction (December 2026).** Earlier versions of this report showed the strategy beating SPY by +7.37 pp a year (21.64% CAGR, Sharpe 0.67). Those numbers came from a look-ahead bug in the point-in-time membership reconstruction. It undid index changes oldest-first, so a stock added to the S&P 500 in 2021 and removed in 2023 was treated as a member in 2020. That let the backtest buy future index additions, such as SEDG and ENPH, before they joined. Undoing changes newest-first fixes it: membership now reconstructs to 503–513 names on every date (previously up to 605). A separate bug double-counted trades across overlapping windows, which inflated the full-sample win rate. All numbers in this report come from the corrected code.

### Charts

![Equity curve vs. SPY](../charts/01_equity_vs_spy.png)

*Figure 1: Strategy and SPY equity curves, normalized to 1.0 starting value. Full period 2020–2024.*

![Monthly returns heatmap](../charts/02_monthly_heatmap.png)

*Figure 2: Year × month heatmap of strategy monthly returns. Green = positive, red = negative.*

![Per-stock contribution](../charts/03_per_stock_contribution.png)

*Figure 3: Cumulative FIFO-paired round-trip PnL by ticker. Green bars = net positive contributors, red = net negative.*

---

## Interpretation

### The strategy does not beat SPY

Over the full five-year sample, the strategy returned 10.32% a year against SPY's 14.36%, with a lower Sharpe ratio (0.45 vs. 0.76) and a deeper max drawdown (−38.83% vs. −33.79%). It took more risk than the index and earned less. On this sample, there is no evidence of an edge.

### Regime dependency is extreme

The windows disagree sharply. The strategy lost 9.44% a year in 2020–2021 while SPY gained 22.80%. It then beat SPY by about 10 pp a year in 2022–2023 and by about 35 pp in 2024. The 2020–2021 loss is consistent with the "momentum crash" pattern documented by Daniel & Moskowitz (2016): after a sharp market decline, the fastest rebounders tend to be the beaten-down stocks that a trailing-return signal ranks lowest. With windows this inconsistent, no single one says much about the strategy.

### The drawdown is the real cost

The −38.83% peak-to-trough drawdown (February to March 2020) is deeper than SPY's −33.79% and took until February 2021 to recover. The longest stretch below a previous high lasted 604 days, from June 2022 to February 2024. The strategy was ahead of SPY on only 19 of 1,257 trading days, the last of them in early March 2020. Most investors would abandon a strategy like that long before the 2024 rally.

### 2024 is an outlier

The 60.66% CAGR in 2024 is exceptional and should not be extrapolated. 2024 featured a narrow mega-cap tech rally driven by AI enthusiasm, a trending environment where momentum signals are almost tautologically effective. A single-year return this high is more likely a favorable regime match than evidence of a persistent edge, and even with it the full sample trails SPY.

---

## Sensitivity Analysis

As a basic robustness check, we varied one parameter at a time over the full 2020–2024 window:

| Variation | Base Case | Alternative | Strategy CAGR | Sharpe | Max Drawdown |
|-----------|-----------|-------------|---------------|--------|--------------|
| Portfolio size | Top 5 | **Top 10** | 11.91% | 0.50 | −39.37% |
| Portfolio size | Top 5 | **Top 20** | 12.77% | 0.55 | −39.81% |
| Portfolio size | Top 5 | **Top 50** | 12.73% | 0.60 | −37.37% |
| Slippage assumption | 5 bps/side | **10 bps/side** | 9.82% | 0.44 | −38.87% |
| Rebalance frequency | Monthly | **Quarterly, Jan/Apr/Jul/Oct** | 31.35% | 0.95 | −31.31% |
| Rebalance frequency | Monthly | **Quarterly, Feb/May/Aug/Nov** | 20.45% | 0.67 | −35.93% |
| Rebalance frequency | Monthly | **Quarterly, Mar/Jun/Sep/Dec** | 16.09% | 0.58 | −43.19% |
| Market trend filter | None | **Cash when SPY < 10-month average** | 4.56% | 0.30 | −47.53% |

Base case for comparison: 10.32% CAGR, Sharpe 0.45, max drawdown −38.83%. SPY: 14.36%, 0.76, −33.79%.

**Observations:**

- **Portfolio size:** Holding more stocks raises the Sharpe ratio steadily (0.45 → 0.50 → 0.55 → 0.60 from 5 to 50 stocks) and lifts CAGR by about 2 pp. No size closes the gap to SPY, and the max drawdown stays near −38% at every size. A drawdown that diversification doesn't reduce comes from market-wide risk, not from any single stock.
- **Higher slippage:** Doubling slippage to 10 bps per side reduces CAGR by about 50 bps. Cost assumptions are not what drives the results.
- **Quarterly rebalance:** Every quarterly schedule beat monthly, but the result depends heavily on which month the quarters start in: 16–31% CAGR and a Sharpe of 0.58–0.95 from the same signal. A 15-point swing from a calendar choice means a five-stock portfolio's results are dominated by timing luck. Quarterly rebalancing may genuinely help (less exposure to short-term reversals), but this sample cannot separate that from luck, so the monthly base case stays.

- **Market trend filter:** Holding cash whenever SPY's last month-end close is below its 10-month average (Faber, 2007) was chosen before looking at results, as the standard fix for momentum crashes. It cuts CAGR from 10.32% to 4.56% and deepens the max drawdown. It did sidestep the March 2020 crash. But in 2022 it moved to cash while the momentum portfolio, heavy in energy stocks, was rising as SPY fell. It then switched back in for December 2022 and again from February 2023, ahead of months of losses. SPY's trend is a poor guide to the risk of a portfolio whose holdings can move very differently from the index.

These are directional checks, not exhaustive robustness testing. A full sensitivity grid across all parameter combinations, plus out-of-sample walk-forward testing, would be needed for a more rigorous validation.

---

## Earlier Period and Data Coverage

Five years is a short sample, so we tried to test 2015–2019, a period the conclusions above were not formed on. The S&P 500 change log is complete from 2015 (20–30 index changes a year, in line with the real rate), but thin before that. So 2015 is the earliest start that keeps point-in-time membership honest.

Prices for December 2013 to 2024 were downloaded from Yahoo Finance in one pass. That avoids joining two downloads, which would create false jumps for stocks that split in between. The new dataset has a coverage problem. Yahoo has no history for many former index members. Most were acquired or delisted, since Yahoo drops a company's history when it stops trading. A few still trade, and Yahoo simply returned no data for them. The further back the period, the more members are missing:

| Year | Index members with prices (main dataset) | Index members with prices (new download) |
|------|------|------|
| 2015 | n/a | 75.3–77.6% |
| 2019 | n/a | 86.4–88.3% |
| 2020–2024 | 99.2–99.8% | 88.7–95.8% |

**How much does that matter?** Running 2020–2024 on both datasets answers it directly:

| Window | Main dataset (99% coverage) | New download (89–96% coverage) |
|--------|-----------------------------|---------------------------------|
| 2020–2021 | −9.44% | −8.98% |
| 2022–2023 | 11.64% | 1.16% |
| 2024 | 60.66% | 58.02% |
| Full 2020–2024 | 10.32% | 6.04% |

A 4–11% coverage gap moved the full-sample CAGR by about 4 pp a year, more than any parameter in the sensitivity analysis. Most of the difference is in 2022–2023. On the main dataset the strategy bought Coterra, Marathon Oil and Hess as top-5 momentum picks in 2022–23. All three are missing from the new download (Marathon Oil and Hess were since acquired), so the strategy held other stocks instead. **Survivorship bias in free data is not a footnote here. It can be the biggest driver of the result.**

**2015–2019 results (new download, 75–88% coverage):**

| | CAGR | Sharpe | Max Drawdown |
|---|---|---|---|
| Strategy (top 5, monthly) | 12.29% | 0.59 | −40.82% |
| Strategy + trend filter | 3.05% | 0.25 | −41.44% |
| SPY buy-and-hold | 11.59% | 0.88 | −19.35% |

With a quarter of index members missing, these numbers are not reliable on their own. Two readings are still useful. First, even in this period the strategy shows no risk-adjusted edge: a similar return to SPY with a much lower Sharpe ratio and twice the drawdown. Second, the trend filter hurts again. That comparison is more trustworthy than either number alone, because both runs share the same missing stocks.

`backtest.py` now prints each window's price coverage and warns below 98%, so a thin dataset can't quietly produce a misleading result.

---

## Limitations

### Data Limitations

- **Survivorship bias is reduced, not eliminated.** The point-in-time universe reconstruction handles visible S&P 500 additions and removals. However, stocks that fully delisted (bankruptcies, acquisitions, going private) are absent from free price feeds and silently drop from the eligible set — a form of delisting bias. The main dataset covers 99%+ of members in 2020–2024. A later download of the same years covers only 89–96%, and that gap alone moved CAGR by about 4 pp a year (see *Earlier Period and Data Coverage*). Ticker renames (FB→META, SQ→XYZ) can appear as add+remove pairs in the change log, and the Alpaca mapping may not perfectly align.
- **yfinance data quality.** Yahoo Finance price data occasionally has gaps, stale prices, adjusted-close anomalies, or missing bars. These are generally minor for large-cap US equities but could affect individual stock-level momentum scores, especially around corporate actions.
- **No survivorship bias in the benchmark.** SPY itself is a clean total-return series and does not suffer from the same reconstruction issues as the individual stock universe.

### Modeling Limitations

- **Slippage is estimated, not measured.** The flat 5 bps assumption is a reasonable estimate for liquid large-cap names in calm markets. During stress periods (March 2020, rate announcement days), actual market impact would be higher. The model does not vary slippage with volatility, volume, or spread.
- **No tax modeling.** Monthly rebalancing generates short-term capital gains, which are taxed at ordinary income rates in the US. After-tax returns would be meaningfully lower than the pre-tax returns reported here. A buy-and-hold SPY position generates far fewer taxable events.
- **No borrow costs or financing.** The backtest assumes fully funded cash positions. A leveraged implementation would incur financing costs not modeled here.
- **No capacity constraints.** The backtest assumes the strategy can deploy capital of any size without market impact. In practice, a top-5 momentum portfolio concentrated in a few names would face capacity limits at institutional scale.
- **No dividend reinvestment timing.** Dividends are captured through adjusted close prices (total return), but the timing of dividend reinvestment within the month is not modeled precisely.

### Statistical Limitations

- **Short sample period.** Five years (2020–2024) is a short window for evaluating a strategy whose academic track record spans nearly a century. The results are heavily influenced by the specific macro events of this period: a pandemic, unprecedented fiscal stimulus, aggressive rate hikes, and an AI-driven tech rally.
- **No out-of-sample forward test.** The 2020–2024 period is the only backtest window. Parameters (12-1, top-5, 5 bps) were chosen based on prior academic literature, not optimized on this data, but they have not been validated on a separate forward window beyond the current paper-trading experiment.
- **Timing luck.** Shifting the quarterly rebalance by one or two months moves CAGR by up to 15 pp (see Sensitivity Analysis). Any single run of a five-stock portfolio is one draw from a wide distribution.
- **Multiple comparison concern.** Reporting results across three regime windows plus a full sample creates four performance figures from one dataset. We transparently report all windows and did not select the best-performing one, but a formal out-of-sample test would strengthen the evidence.

---

## Next Steps

### Immediate improvements

1. **Get survivorship-free price data.** Free sources drop companies after they delist, and that bias moved results by about 4 pp a year in this project. A dataset that keeps delisted companies (for example CRSP through a university, or paid vendors such as Norgate or Sharadar) would make a clean, longer test possible, back to 2000 or earlier. This is the single highest-impact addition to the project's credibility.

2. **Expanded sensitivity grid.** Test all combinations of: portfolio size (3/5/10/20), slippage (2/5/10/20 bps), lookback window (6-1, 12-1, 6-0, 12-0), and skip month (0/1/2). A single combined report would show which parameters drive results and which are robust.

3. **Measure timing luck systematically.** Re-run with every rebalance offset (each quarterly start month, and different trading days of the month for monthly) and report the spread of outcomes instead of a single number.

### Medium-term exploration

4. **Factor decomposition.** Regress strategy returns against common factors (market, size, value, momentum itself) to isolate how much of the excess return is pure momentum alpha vs. incidental exposure to other factors.

5. **Alternative universes.** Test the same signal on the NASDAQ-100 (tech-heavy, higher-beta), S&P 400 mid-caps, or a sector-neutral construction that forces equal sector weights in the top-N portfolio to reduce concentration risk.

6. **Risk management overlays.** A trend filter on SPY was tested and hurt in both periods (see Sensitivity Analysis). Volatility-targeted sizing based on the strategy's own recent returns (Barroso & Santa-Clara, 2015) targets the portfolio's actual risk rather than the index's, and is the natural next overlay to test. It should be tested on a longer, survivorship-free sample, not tuned on these five years.

### Live execution roadmap

7. **Paper-trading results documentation.** After 6–12 months of live paper trading, produce a comparison between paper-trading fills and the backtest's theoretical fills over the same period. This directly tests the slippage assumption.

8. **Order management improvements.** Track actual fill prices (not just notional request prices) by polling Alpaca order status after submission. This would close the gap between what the backtest assumes and what live execution achieves.

---

## Conclusion

With honest point-in-time membership and transaction cost modeling, a simple 12-1 momentum strategy on S&P 500 stocks did not beat SPY over 2020–2024: 10.32% a year against 14.36%, a Sharpe ratio of 0.45 against 0.76, and a deeper drawdown. Changing the portfolio size or the cost assumption doesn't change that. The only variant that beats SPY, quarterly rebalancing, does so by an amount that depends on the calendar month it starts in. A standard market trend filter made results worse. A rough test on 2015–2019 also shows no risk-adjusted edge, though gaps in free data limit what that period can show.

The project's most instructive result came from its own bug. A look-ahead error in the index membership reconstruction turned a strategy that trails the market into one that appeared to beat it by 7 pp a year. Finding and fixing that is the kind of validation that separates a research pipeline from a backtest that tells you what you want to hear.

The project's value is not as a live trading strategy but as a transparent, well-documented research pipeline. It forces the builder to confront the questions that separate serious quantitative work from naive backtesting: survivorship bias, transaction costs, regime dependency, and the gap between theoretical results and executable reality.

The next step that would most improve the project's credibility is survivorship-free price data. In this project, the free data's missing companies moved results more than any strategy parameter did.
