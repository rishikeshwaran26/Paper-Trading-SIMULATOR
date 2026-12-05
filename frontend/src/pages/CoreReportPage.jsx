import { useState } from "react";
import { api } from "../api.js";
import { ErrorBanner, Loading } from "../components/Status.jsx";
import { useApi } from "../useApi.js";
import { rankGapBands } from "../coreGapBands.js";
import TimeAnalysis from "../components/TimeAnalysis.jsx";

const dates = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "UTC" });
const formatDate = value => dates.format(new Date(value));
const signedPercent = new Intl.NumberFormat("en-IN", {
  style: "percent", signDisplay: "exceptZero", minimumFractionDigits: 2, maximumFractionDigits: 2,
});
const formatMove = value => value == null ? "—" : signedPercent.format(value / 100);
const declineRate = new Intl.NumberFormat("en-IN", { style: "percent", maximumFractionDigits: 2 });
const countFormat = new Intl.NumberFormat("en-IN");
const months = new Intl.DateTimeFormat("en-IN", { month: "long", timeZone: "UTC" });
const shortMonths = new Intl.DateTimeFormat("en-IN", { month: "short", timeZone: "UTC" });
const marketCaps = [
  { label: "All", value: "all" },
  { label: "Large", value: "Large Cap" },
  { label: "Mid", value: "Mid Cap" },
  { label: "Small", value: "Small Cap" },
];
const closeComparison = { field: "next_close_pct", price: "close", label: "Closed below open" };
const lowComparison = { field: "next_low_pct", price: "low", label: "Traded below open" };
const timeFrames = [
  [0, "Entire day"], [1, "1 minute"], [2, "2 minutes"], [5, "5 minutes"],
  [10, "10 minutes"], [15, "15 minutes"], [30, "30 minutes"], [60, "1 hour"],
  [120, "2 hours"], [180, "3 hours"], [240, "4 hours"], [300, "5 hours"], [360, "6 hours"],
];

function cutoffTime(minutes) {
  const end = 9 * 60 + 15 + minutes;
  return `${String(Math.floor(end / 60)).padStart(2, "0")}:${String(end % 60).padStart(2, "0")}`;
}
const openingAnalyses = [
  { id: "second-analysis", title: "2nd analysis", range: "above +5%",
    qualifies: match => match.opens_above_five_pct === true },
  { id: "third-analysis", title: "3rd analysis", upperLimit: 10 },
  { id: "fourth-analysis", title: "4th analysis", upperLimit: 9 },
  { id: "fifth-analysis", title: "5th analysis", upperLimit: 8 },
  { id: "sixth-analysis", title: "6th analysis", upperLimit: 7 },
  { id: "seventh-analysis", title: "7th analysis", upperLimit: 6 },
  { id: "eighth-analysis", title: "8th analysis", range: "below +5%",
    qualifies: match => match.opens_below_five_pct === true },
  { id: "ninth-analysis", title: "9th analysis", range: "above +10%",
    qualifies: match => match.opens_above_ten_pct === true },
];

function summarizeDeclines(matches, comparison) {
  const comparable = matches.filter(match => Number.isFinite(match.next_open_pct) && Number.isFinite(match[comparison.field]));
  const declined = comparable.filter(match => {
    const drop = match.next_open_pct - match[comparison.field];
    if (drop <= 0) return false;
    if (!comparison.minimumDrop) return true;
    // Prices are shown relative to the freeze-day close. Rebase the drop to
    // the next-session open before comparing with the user's threshold.
    const dropFromOpen = drop / (100 + match.next_open_pct) * 100;
    return dropFromOpen >= comparison.minimumDrop - 1e-10;
  }).length;
  const rate = comparable.length && !comparison.invalid ? declined / comparable.length : null;
  const rateClass = rate === null || rate === 0.5 ? "muted" : rate < 0.5 ? "neg" : "pos";
  const rateLabel = rate === null ? "Rate unavailable"
    : `${countFormat.format(declined)} of ${countFormat.format(comparable.length)} (${declineRate.format(rate)})`;
  return { rateClass, rateLabel, missing: matches.length - comparable.length };
}

function filterMatches(days, qualifies) {
  return days.map(day => {
    const matches = day.matches.filter(qualifies);
    return { ...day, matches, count: day.available ? matches.length : null };
  });
}

export default function CoreReportPage() {
  const { data, loading, error, reload } = useApi(api.coreFirstAnalysis);
  const [marketCap, setMarketCap] = useState("all");
  const [showLow, setShowLow] = useState(false);
  const [minimumDropInput, setMinimumDropInput] = useState("");
  const [minutes, setMinutes] = useState(0);
  const [requestedWindows, setRequestedWindows] = useState(false);
  const intraday = useApi(() => requestedWindows ? api.coreOpeningWindows() : Promise.resolve(null), [requestedWindows]);
  const minimumDrop = Number(minimumDropInput);
  const invalidMinimum = !Number.isFinite(minimumDrop) || minimumDrop < 0 || minimumDrop > 100;
  const comparison = showLow ? {
    ...lowComparison,
    minimumDrop,
    invalid: invalidMinimum,
    label: !invalidMinimum && minimumDrop > 0
      ? `Low at least ${minimumDrop}% below open`
      : lowComparison.label,
  } : closeComparison;
  const allDays = data?.days ?? [];
  const cappedDays = marketCap === "all" ? allDays
    : filterMatches(allDays, match => match.market_cap === marketCap);
  const days = minutes === 0 ? cappedDays : cappedDays.map(day => ({
    ...day,
    matches: day.matches.map(match => {
      const window = intraday.data?.windows[`${match.symbol}|${match.next_date}`]?.[minutes];
      return { ...match, next_close_pct: window?.close ?? null, next_low_pct: window?.low ?? null };
    }),
  }));
  const unclassified = allDays.flatMap(day => day.matches).filter(match => !match.market_cap).length;
  const missingOpen = days.flatMap(day => day.matches).filter(match => !Number.isFinite(match.next_open_pct)).length;
  const matchesInScope = days.flatMap(day => day.matches);
  const windowCoverage = matchesInScope.filter(match => Number.isFinite(match.next_close_pct)).length;
  const waitingForWindows = minutes > 0 && !intraday.data && !intraday.error;
  const status = <>
    {loading && <Loading label="Reading historical trading sessions…" />}
    <ErrorBanner error={error} onRetry={reload} />
    {data && !days.length && <p className="muted">No cached NSE sessions available.</p>}
  </>;

  return (
    <section aria-label="Core analyses">
      <div className="card core-cap-filter">
        <div>
          <strong id="core-market-cap">Market cap</strong>
          <div className="muted">AMFI category on the freeze date.
            {data?.market_cap_available && unclassified > 0 &&
              ` ${countFormat.format(unclassified)} unclassified matches are included only under All.`}
            {data && !data.market_cap_available && " Historical AMFI data is unavailable."}
          </div>
        </div>
        <div className="core-report-controls">
          <div className="seg" role="group" aria-labelledby="core-market-cap">
            {marketCaps.map(({ label, value }) => (
              <button key={value} type="button" className={marketCap === value ? "on" : ""}
                aria-pressed={marketCap === value} onClick={() => setMarketCap(value)}>
                {label}
              </button>
            ))}
          </div>
          <div className="seg">
            <button type="button" className={showLow ? "on" : ""} aria-pressed={showLow}
              aria-label="Compare next-session low to open" onClick={() => setShowLow(value => !value)}>
              Low: {showLow ? "On" : "Off"}
            </button>
          </div>
          {showLow && (
            <label className="core-report-minimum-drop">
              Minimum drop %
              <input type="number" min="0" max="100" step="any" placeholder="Any"
                aria-invalid={invalidMinimum}
                aria-describedby={invalidMinimum ? "core-drop-error" : undefined}
                value={minimumDropInput} onChange={event => setMinimumDropInput(event.target.value)} />
            </label>
          )}
          <label className="core-report-timeframe">
            Time frame
            <select value={minutes} onChange={event => {
              const selected = Number(event.target.value);
              setMinutes(selected);
              if (selected > 0) setRequestedWindows(true);
            }}>
              {timeFrames.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <span className="muted" aria-live="polite">{comparison.label}</span>
        </div>
        {showLow && invalidMinimum &&
          <p className="neg core-report-window-status" id="core-drop-error">Enter a percentage from 0 to 100, or leave it blank for Any.</p>}
        {minutes > 0 && <div className="core-report-window-status">
          <span className="muted">09:15–{cutoffTime(minutes)} IST
            {intraday.data?.archive_available &&
              ` · ${countFormat.format(windowCoverage)} of ${countFormat.format(matchesInScope.length)} matches with verified window data`}
          </span>
          {waitingForWindows && <Loading label="Reading local minute candles…" />}
          <ErrorBanner error={intraday.error} onRetry={intraday.reload} />
          {intraday.data && !intraday.data.archive_available && <p className="muted">The local minute archive is incomplete.</p>}
        </div>}
      </div>
      <div className="report-sections">
        <AnalysisReport id="first-analysis" title="1st analysis" days={days} comparison={comparison} initiallyOpen>
          {status}
        </AnalysisReport>
        {openingAnalyses.map(({ id, title, upperLimit, qualifies, range }) => {
          const filteredDays = filterMatches(days, qualifies ?? (
            match => Number.isInteger(match.open_gap_ceiling) && match.open_gap_ceiling <= upperLimit
          ));
          return (
            <AnalysisReport key={id} id={id} title={title} days={filteredDays} comparison={comparison}>
              <p className="muted">
                20% freeze candidates that opened {range ?? `above +5% and up to +${upperLimit}%`} on the next session,
                measured from the freeze-day close.
                {missingOpen > 0 && ` ${countFormat.format(missingOpen)} candidates lacked an eligible opening price.`}
              </p>
              {status}
            </AnalysisReport>
          );
        })}
        <MainAnalysis days={days} ready={!!data && (minutes === 0 || !!intraday.data?.archive_available)}
          minutes={minutes} />
        <TimeAnalysis cap={marketCap} />
      </div>
      {days.length > 0 && <>
        <p className="muted">
          The daily high and close must both be within {data.tolerance} percentage points of +{data.target_pct}%,
          and the close must be within that same tolerance of the high. Cached bhavcopy prices identify
          candidates at the close. Official circuit status and lock duration require separate data.
        </p>
        <p className="muted">
          Outside 2025, follow-ups use the next cached session when its reported previous close
          matches the freeze-day close.
        </p>
      </>}
    </section>
  );
}

function MainAnalysis({ days, ready, minutes }) {
  const [year, setYear] = useState("all");
  const [showAll, setShowAll] = useState(false);
  const years = [...new Set(days.map(day => day.date.slice(0, 4)))].sort().reverse();
  const bands = rankGapBands(days, year);
  const { measured, down } = bands.find(band => band.lower === 1 && band.upper === 20);
  const visibleBands = showAll ? bands : bands.slice(0, 10);
  const rateText = (n, total) => total ? declineRate.format(n / total) : "—";
  return (
    <details className="core-report-group">
      <summary id="main-analysis">
        <span>Main Analysis</span>
        {ready && measured > 0 && <span className="core-report-count">
          1–20% overall · {down} of {measured} closed below open ({rateText(down, measured)})
        </span>}
      </summary>
      <div className="core-report-children">
        <section className="card top-gainers-results" aria-label="Opening gap bands">
          <div className="top-gainers-summary">
            <strong>Next-session close below open · {minutes ? `first ${minutes} min` : "entire day"}</strong>
            <label className="core-report-timeframe">Freeze year
              <select value={year} onChange={event => setYear(event.target.value)}>
                <option value="all">All years</option>
                {years.map(value => <option key={value}>{value}</option>)}
              </select>
            </label>
          </div>
          {ready ? <div className="table-wrap">
            <table className="table">
              <thead><tr>
                <th scope="col">Opening gap</th><th scope="col" className="num">Matches</th>
                <th scope="col" className="num">Usable closes</th><th scope="col" className="num">Closed below open</th>
                <th scope="col" className="num">Decline rate</th>
              </tr></thead>
              <tbody>{visibleBands.map(({ lower, upper, matches, measured, down, rate }) => (
                <tr key={`${lower}-${upper}`}>
                  <th scope="row">&gt;{lower}% to &lt;{upper}%</th>
                  <td className="num">{matches}</td><td className="num">{measured}</td>
                  <td className="num">{down}</td>
                  <td className={`num ${rate == null || rate === 0.5 ? "muted" : rate > 0.5 ? "pos" : "neg"}`}>
                    {rateText(down, measured)}
                  </td>
                </tr>
              ))}</tbody>
            </table>
          </div> : <p className="muted top-gainers-footnote">Awaiting usable price data for this time frame.</p>}
          {ready && <div className="top-gainers-summary">
            <span className="muted">{visibleBands.length} of {bands.length} ranges · highest decline rate first</span>
            <button type="button" aria-expanded={showAll} onClick={() => setShowAll(value => !value)}>
              {showAll ? "Show top 10" : `Show all ${bands.length} ranges`}
            </button>
          </div>}
          <p className="muted top-gainers-footnote">
            Gaps are measured from the freeze-day close. Each range excludes its exact endpoints.
            A stock-day can qualify for several ranges and counts once in the overall result.
            This measure always uses the close, including when Low is on.
          </p>
        </section>
      </div>
    </details>
  );
}

function AnalysisReport({ id, title, days, comparison, initiallyOpen = false, children }) {
  const daysByYear = new Map();
  for (const day of days) {
    const year = Number(day.date.slice(0, 4));
    if (!daysByYear.has(year)) daysByYear.set(year, []);
    daysByYear.get(year).push(day);
  }
  const years = [...daysByYear.keys()].sort((a, b) => b - a);
  const matches = days.flatMap(day => day.matches);
  const { rateClass, rateLabel } = summarizeDeclines(matches, comparison);

  return (
    <details className="core-report-group" open={initiallyOpen}>
      <summary id={id}>
        <span>{title}</span>
        {years.length > 0 && <>
          <span className="core-report-count">{countFormat.format(matches.length)} matches</span>
          <strong className={rateClass} title={comparison.label}>{rateLabel}</strong>
        </>}
      </summary>
      <div className="core-report-children">
        {children}
        {years.map(year => (
          <YearReport key={year} analysisId={id} year={year} days={daysByYear.get(year)} comparison={comparison}
            initiallyOpen={year === (daysByYear.has(2025) ? 2025 : years[0])} />
        ))}
      </div>
    </details>
  );
}

function YearReport({ analysisId, year, days, comparison, initiallyOpen }) {
  const matches = days.flatMap(day => day.matches);
  const { rateClass, rateLabel } = summarizeDeclines(matches, comparison);
  const availableMonths = [...new Set(days.map(day => Number(day.date.slice(5, 7)) - 1))];

  return (
    <details className="core-report-group" open={initiallyOpen}>
      <summary>
        <span>{year}</span>
        <span className="core-report-count">{days.some(day => day.available) ? `${matches.length} matches` : "Data unavailable"}</span>
        <strong className={rateClass} title={comparison.label}>{rateLabel}</strong>
      </summary>
      <div className="core-report-children">
        {availableMonths.map(month => (
          <MonthReport key={month} analysisId={analysisId} year={year} month={month} days={days} comparison={comparison} />
        ))}
      </div>
    </details>
  );
}

function MonthReport({ analysisId, year, month, days, comparison }) {
  const monthStart = new Date(Date.UTC(year, month, 1));
  const prefix = monthStart.toISOString().slice(0, 7);
  const monthDays = days.filter(day => day.date.startsWith(prefix));
  const matches = monthDays.flatMap(day => day.matches);
  const { rateClass, rateLabel } = summarizeDeclines(matches, comparison);
  const lastDay = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  const weeks = [[1, 7], [8, 14], [15, 21], [22, lastDay]];

  return (
    <details className="core-report-group" open={year === 2025 && month === 0}>
      <summary>
        <span>{months.format(monthStart)}</span>
        <span className="muted">4 weekly reports</span>
        <span className="core-report-count">{monthDays.some(day => day.available) ? `${matches.length} matches` : "Data unavailable"}</span>
        <strong className={rateClass} title={comparison.label}>{rateLabel}</strong>
      </summary>
      <div className="core-report-children">
        {weeks.map(([start, end], index) => (
          <WeekReport key={start} week={index + 1} monthKey={`${analysisId}-${prefix}`} comparison={comparison}
            period={`${start}–${end} ${shortMonths.format(monthStart)} ${year}`}
            days={monthDays.filter(day => {
              const dayOfMonth = Number(day.date.slice(-2));
              return dayOfMonth >= start && dayOfMonth <= end;
            })} />
        ))}
      </div>
    </details>
  );
}

function WeekReport({ week, monthKey, period, days, comparison }) {
  const covered = days.filter(day => day.available).length;
  const matches = days.flatMap(day => day.matches.map(match => ({ ...match, freezeDate: day.date })));
  const unique = new Set(matches.map(match => match.symbol)).size;
  const { rateClass, rateLabel, missing } = summarizeDeclines(matches, comparison);
  const showLow = comparison.field === lowComparison.field;
  const heading = `week-${monthKey}-${week}`;
  const nextHeading = `${heading}-next-session`;

  return (
    <details className="core-report-group core-report-week">
      <summary id={heading}>
        <span>Week {week} Analysis</span>
        <span className="muted">{period}</span>
        <span className="core-report-count">{covered > 0 ? `${matches.length} matches` : "Data unavailable"}</span>
        <strong className={rateClass} title={comparison.label}>{rateLabel}</strong>
      </summary>
      <div className="core-report-children">
        <div className="card top-gainers-results">
          <div className="top-gainers-summary">
            {covered > 0 && <strong>{unique} unique symbols · {matches.length} stock-day matches</strong>}
            <span className="muted">{covered} of {days.length} sessions with usable data</span>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th scope="col">Session</th><th scope="col">Count</th><th scope="col">Matching symbols</th></tr></thead>
              <tbody>{days.map(day => (
                <tr key={day.date}>
                  <th scope="row">{formatDate(day.date)}</th>
                  <td>{day.count ?? "—"}</td>
                  <td>{!day.available ? "Data unavailable" :
                    day.matches.length ? day.matches.map(match => match.symbol).join(", ") : "None"}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </div>
      {matches.length > 0 && (
        <section className="card top-gainers-results" aria-labelledby={nextHeading}>
          <div className="top-gainers-summary">
            <strong id={nextHeading}>Next trading day by stock</strong>
            <span className="muted">
              {comparison.label}: <strong className={rateClass}>{rateLabel}</strong>
              {missing > 0 && ` · ${missing} missing open or ${comparison.price}`}
            </span>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead><tr>
                <th scope="col">Symbol</th>
                <th scope="col">Freeze date</th>
                <th scope="col">Next trading date</th>
                <th scope="col" className="num">Open %</th>
                {showLow && <th scope="col" className="num">Low %</th>}
                <th scope="col" className="num">Close %</th>
              </tr></thead>
              <tbody>{matches.map(match => (
                <tr key={`${match.freezeDate}-${match.symbol}`}>
                  <th scope="row">{match.symbol}</th>
                  <td>{formatDate(match.freezeDate)}</td>
                  <td>{match.next_date ? formatDate(match.next_date) : "—"}</td>
                  <td className="num">{formatMove(match.next_open_pct)}</td>
                  {showLow && <td className="num">{formatMove(match.next_low_pct)}</td>}
                  <td className="num">{formatMove(match.next_close_pct)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <p className="muted top-gainers-footnote">
            Displayed prices are percentage changes from the freeze-day close.
            A dash indicates unavailable next-session data.
          </p>
        </section>
      )}
      </div>
    </details>
  );
}
