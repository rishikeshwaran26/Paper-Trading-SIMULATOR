# ShivTech — Trading & Research

ShivTech uses a shared responsive layout with light and dark themes, a profile
menu, and an expandable trading calendar. The theme preference is saved in the
browser. Shared loading indicators animate market bars and respect the operating
system's reduced-motion preference. Loading states show only the animated bars
and their status text; the legacy circular spinner has been removed.
Typography, tables, forms, and cards share
the same color and spacing system across the application.

A virtual-money trading simulator for Indian stocks. Create multiple "strategy"
portfolios, buy/sell at live prices, and — the whole point — keep a **trade
journal** that records *why* each trade was made, so you can later check whether
your reasoning actually held up.

All phases built: core engine → Flask REST API → React frontend → live NSE
prices (with Yahoo fallback) + price charts → alerts, snapshots, comparison,
analytics, auth → SQLite storage → watchlist, symbol search, auto-updating
quotes (Groww-style) → **short selling**.

**Short selling:** four trade actions — BUY/SELL for long positions, and
SHORT/COVER for short ones. A short is stored as a negative holding quantity,
so one formula handles P&L for both sides (you profit when the price falls).
Journal analytics break out long vs short performance separately, since
betting on a rise and betting on a fall are different skills. Known
simplifications: no borrow fee or margin interest is modeled, and intraday
shorts are not force-squared-off at end of day.

**Report → Market-Cap Classification:** the report combines the current NSE and
BSE active-equity security lists, deduplicates companies by ISIN, and shows the
latest normalized AMFI Large/Mid/Small Cap counts. Any exchange-listed equity
absent from the latest AMFI period, including a newly listed IPO, is shown
separately as **New / pending classification**. The last successful report is
saved locally for offline viewing, with source links and the classification
period displayed in the UI. Exchange coverage also shows NSE-listed, BSE-listed,
dual-listed, NSE-only, and BSE-only unique-company counts.

**Analysis → Top Percentage Gainers:** ranks NSE equity stocks by the percentage
change from their first available close to their last available close in a
selected year, month, or date range. The table displays those exact close prices
and dates, trading-day counts, and supports market-cap and top-result filters.
It reads locally cached NSE bhavcopy sessions.

**Analysis → Gap Hunter** ranks NSE EQ series by the nearest-rank 25th percentile
of daily `(high − low) / low × 100` ranges. Ties use lower population standard
deviation, then higher median, then symbol. Choose a month, year, date range or
all cached history. The minimum valid session count starts at five and is
adjustable. Coverage is relative to usable local sessions in the selected period.
Analysis tables use theme-aware row colors, and Gap Hunter highlights its primary ranking score.

**Core** opens `/core/report` directly. **1st analysis** lists daily and weekly
counts of NSE EQ upper-circuit candidates for every year in the local cache.
Under **1st analysis**, each month is split into four reports:
days 1–7, 8–14, 15–21 and 22 through month end. The analysis, year, month and week headers show the
match count and close-below-open rate in red below 50%, green above 50%, and
neutral at 50%. Rates use all matches in the period with both follow-up prices.
The 2025 session calendar follows the [NSE 2025 capital market holiday circular](https://nsearchives.nseindia.com/content/circulars/CMTR65587.pdf)
and includes the [February 1 budget session](https://nsearchives.nseindia.com/content/circulars/CMTR65729.pdf).
For other years, follow-ups use the next cached session only when its reported
previous close matches the freeze-day close.
The high
and close must each be within 0.15 percentage points of +20% versus the previous
close, with the close within 0.15 points of the high. This is a daily-price
estimate of candidates, not a confirmation of exchange limits or lock duration.
Each match shows the next trading session’s open and close as percentage changes
from its freeze-day close. Missing next-session prices appear as dashes.
The table summarizes the count and percentage closing below the next-session
open, using only matches with both prices available.
**2nd analysis** repeats the breakdown for candidates whose next-session open
was strictly more than 5% above the freeze-day close.
**3rd–7th analyses** limit those candidates to opening moves above 5%, with
inclusive upper limits of 10%, 9%, 8%, 7%, and 6%, respectively.
**8th analysis** keeps next-session opens strictly below +5%, including flat
and negative opens.
**9th analysis** keeps next-session opens strictly above +10% versus the
freeze-day close.
**Main Analysis** (10th) ranks all 190 pairs of whole-percentage opening-gap
limits from 1% through 20%. Both limits are strict. For example, an exact 6%
gap qualifies for the 5–7% range and is excluded from 5–6% and 6–7%.
Ranges overlap. The overall count uses the full 1–20% range once. The first
ten rows are visible by default and the table can expand to show all 190. Each row
shows stock-day matches, usable closes, closes strictly below the open, and
their share of usable closes. Ties are ordered by usable sample count and then
by opening gap. Choose a freeze year or all years. Market cap and time frame
apply. This directional study always uses the close. A 1% or 2% short target
requires a separate measurement.
The Core market-cap filter applies to every analysis and all period totals.
Large, Mid, and Small use the cached historical AMFI classification on the
freeze date. All also includes matches without a historical classification.
For analyses 1–9, the Low toggle adds next-session Low % and changes the decline rates to
the share that traded strictly below the open. With Low off, the rates use
the close versus the open.
With Low on, **Minimum drop %** defaults to Any. A positive threshold counts
lows at least that percentage below the next-session open. It uses the selected
time frame and keeps all matches with both prices in the rate denominator.
The Core time frame defaults to **Entire day**. Shorter windows, including
1, 2, 5 and 10 minutes, start at
09:15 IST and use the final included minute candle's close and the lowest low
in the window. Only complete, consecutive windows whose first open agrees
with the daily bhavcopy open are used. The daily open and all candidate
filters stay the same, and windows without verified minute data are excluded
from the rate. The app computes all windows from the local archive in one pass
and caches the result until its inputs change.

**Core → Time Analysis** opens below Main Analysis. It defaults to the original
5%–10% opening gap. Select the broader 1%–20% or the 1%–2% gap, change
the market cap, or compare sessions through 2025 with 2026. The tables show
average and median drops, 1% and 2% touches, cumulative dips and minute closes,
and the ranked intraday windows. Choose **All starts** to browse all 70,500
windows or select a specific entry minute. Each ranking shows counts and rates
against the same verified stock-days. The analysis loads on first expansion,
and verified candles are cached locally until the daily, minute or AMFI inputs change.

**Minute-by-minute timing study (December 2026).** Of 3,803 freeze candidates
with a next-session opening gap strictly between 1% and 20%, 1,553 had a full
set of 375 valid one-minute candles and an opening price matching bhavcopy.
These sessions ran from January 3, 2022 through November 13, 2026. Keeping the
same stock-days at each cutoff, 1,259 (81.07%) recorded a low below the session
open in the first minute, while 576 (37.09%) finished that minute below it.
The highest closing-below-open share was at 15:30 IST, with 810 of 1,553
(52.16%). The pre-2026 peak at 15:21 recorded 560 of 1,046 before 2026 and
246 of 507 during 2026. The comparison uses recorded minute prices, including
zero-volume bars. A dip measures direction only. The local timing study export
in `data/main_analysis_time_windows.csv` contains all 70,500 minute-aligned
windows and distinguishes the original 09:15 open from each window's own open.

For the original opening gap strictly between 5% and 10%, 570 of 1,471
qualifying stock-days had verified full-session candles. The table measures
the fall from the 09:15 open to the lowest recorded price within each window.
Each average includes all 570 stock-days, with zero assigned when the open
was the lowest price. Target counts measure recorded touches.

| Minutes from open | Average drop | Median drop | Reached 1% | Reached 2% |
|---:|---:|---:|---:|---:|
| 1 | 1.75% | 1.43% | 340 | 223 |
| 2 | 2.11% | 1.85% | 379 | 269 |
| 3 | 2.38% | 2.14% | 396 | 295 |
| 5 | 2.70% | 2.41% | 411 | 318 |
| 10 | 3.10% | 2.80% | 430 | 346 |
| 15 | 3.36% | 2.97% | 438 | 359 |

**Dashboard → Market Movers:** three interactive column charts show the top five
NSE stocks for the current year, month, and latest cached session. Each chart
shows percentage change on a common scale within the panel. Select a bar to
open that stock's candlestick chart. The month-to-date card compares the first
available in-month close with the previous cached session close, so a month
with only one session still shows that session's real movement instead of 0%.
Each period has a compact toggle for the previous year, month, or completed
session without crowding the dashboard.

**About "real-time":** there is no free official real-time API for NSE.
`nsepython` gives real-time quotes when NSE doesn't block your IP (home
connections in India usually work); Yahoo Finance is the always-working
fallback at ~15 min delay. The UI polls and re-renders on its own either way.
If you ever open a broker account with a free API (e.g. AngelOne SmartAPI),
implement its `get_prices()` in `engine/prices.py` and add it to the chain —
nothing else changes.

> A fuller architecture README is meant to be written by hand — see
> [README_OUTLINE.md](README_OUTLINE.md) for the scaffold and the raw design
> decisions to write it from.

## Run it

One-time setup:

```bash
pip install -r requirements.txt
cd frontend && npm install && cd ..
```

Every time — two terminals:

```bash
# terminal 1 — backend  (http://127.0.0.1:5000)
python run_api.py

# terminal 2 — frontend (http://localhost:5173)
cd frontend
npm run dev
```

Open http://localhost:5173 — first run offers "create your account".

```bash
python main.py                  # CLI — same database as the web app
python -m pytest -q             # 113 tests
python -m engine.pricecheck     # which live price sources work from YOUR machine
python -m engine.migrate        # one-shot: import old JSON data into SQLite
```

## Storage

Everything lives in one SQLite file: `data/papertrading.db` (created
automatically). The CLI and the web app read and write the **same** database —
one source of truth, two frontends. If you have data from the earlier JSON-file
era, `python -m engine.migrate` imports it (originals are left untouched).

## Historical AMFI data

Place verified AMFI half-year workbooks in `data/amfi/` and run the following from the project root after installing the Python requirements.

```bash
python -m scripts.normalize_amfi
```

The command builds `data/amfi_historical.csv` from local workbooks. For example, the report ending 30 June 2026 supplies classifications and ranks for 1 July through 31 December 2026 under the project's half-year convention. The workbook's reporting date does not establish its actual publication timestamp. A historical row displays the original NSE symbol with `(-)` when its period or verified rank is unavailable. Price studies can still finish when the enrichment file is missing.

## Layout

| File | What it holds |
|------|---------------|
| `engine/models.py` | Data shapes: `Holding`, `Transaction`, `ClosedLot` |
| `engine/portfolio.py` | The trading rules: `buy`, `sell`, P&L, `review` |
| `engine/manager.py` | Storage-agnostic strategy collection + leaderboard |
| `engine/journal.py` | Journal analytics (Python reference implementation) |
| `engine/db.py` | SQLite schema, connections, transactions |
| `engine/repository.py` | All SQLite persistence (portfolios, alerts, snapshots, prices, users) + SQL analytics |
| `engine/migrate.py` | JSON → SQLite one-shot migration |
| `engine/prices.py` | Live price sources: NSE → Yahoo fallback chain, caching, history |
| `engine/alerts.py` / `snapshots.py` | Alert + snapshot domain objects |
| `engine/cli.py` | The interactive terminal menu |
| `api/routes.py` | REST endpoints (HTTP ↔ engine translation) |
| `api/auth.py` | Accounts, password hashing, bearer tokens |
| `api/jobs.py` | Background worker: live prices, alert checks, daily snapshots |
| `frontend/src/` | React app: dashboard, detail + price charts, journal, analytics, compare, alerts |
| `tests/` | 113 tests documenting every rule |

## Key design ideas

- **Average-cost holdings, FIFO journal linking.** Your position uses a single
  average price. On top of that, each sell records *which buys it closed* (FIFO)
  so the journal can attribute realized profit back to the confidence and tags
  you set when buying.
- **The transaction record IS the journal entry.** Every buy/sell carries its
  own `reason` / `confidence` / `tags` / `review`.
- **Prices come from outside the engine** — it only ever receives a
  `{symbol: price}` dict. Live sources (NSE, then Yahoo) feed a persistent price
  table; a network failure degrades to last-known prices, never a crash.
- **Storage behind a seam.** Trading logic never touches persistence directly;
  swapping JSON files for SQLite touched the repository layer and almost
  nothing else. `closed_lots` is a real table, so "win rate by tag" is a SQL
  GROUP BY instead of a Python loop.
- **Every route is user-scoped** via the auth token — no hardcoded "the one
  user", so multi-user is a data change, not a rewrite.

## The journal questions this is built to answer

- Do my **high-confidence** trades actually make more money? → Analytics page,
  "avg P&L by confidence"
- Do my **'technical breakout'** trades beat my **'earnings play'** trades? →
  "win rate by tag"
- Do I hold **losers longer than winners** (disposition effect)? → the
  winners-vs-losers holding-duration comparison
