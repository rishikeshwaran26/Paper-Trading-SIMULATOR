import { useState } from "react";
import { api } from "../api.js";
import { ErrorBanner, Loading } from "../components/Status.jsx";

const year = new Date().getFullYear();
const format = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const dates = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "UTC" });
const formatDate = value => dates.format(new Date(value));

export default function GapHunter() {
  const [period, setPeriod] = useState("month");
  const [month, setMonth] = useState(`${year}-01`);
  const [selectedYear, setSelectedYear] = useState(year - 1);
  const [start, setStart] = useState(`${year - 1}-01-01`);
  const [end, setEnd] = useState(`${year - 1}-12-31`);
  const [limit, setLimit] = useState(25);
  const [minimum, setMinimum] = useState(5);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function run(event) {
    event.preventDefault();
    setBusy(true);
    setResult(null);
    setError(null);
    try {
      const params = { limit, min_sessions: minimum };
      if (period === "overall") {
        params.period = "overall";
      } else if (period === "month") {
        const [y, m] = month.split("-").map(Number);
        params.start = `${month}-01`;
        params.end = `${month}-${new Date(y, m, 0).getDate()}`;
      } else if (period === "year") {
        params.start = `${selectedYear}-01-01`;
        params.end = `${selectedYear}-12-31`;
      } else {
        Object.assign(params, { start, end });
      }
      setResult(await api.gapHunter(params));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return <section className="gap-hunter-analysis" id="gap-hunter" aria-labelledby="gap-hunter-title">
    <h2 id="gap-hunter-title">Gap Hunter</h2>
    <p className="muted">Find NSE EQ symbols with large, steady intraday ranges.</p>
    <form className="card top-gainers-filters" onSubmit={run}>
      <label>Period<select value={period} onChange={e => setPeriod(e.target.value)}>
        <option value="month">Month</option><option value="year">Year</option>
        <option value="range">Date range</option><option value="overall">Overall</option>
      </select></label>
      {period === "month" && <label>Month<input type="month" value={month} onChange={e => setMonth(e.target.value)} required /></label>}
      {period === "year" && <label>Year<input type="number" min="1990" max={year} value={selectedYear} onChange={e => setSelectedYear(e.target.value)} required /></label>}
      {period === "range" && <>
        <label>Start date<input type="date" value={start} onChange={e => setStart(e.target.value)} required /></label>
        <label>End date<input type="date" min={start} value={end} onChange={e => setEnd(e.target.value)} required /></label>
      </>}
      <label>Minimum sessions<input type="number" min="1" value={minimum} onChange={e => setMinimum(e.target.value)} required /></label>
      <label>Top results<select value={limit} onChange={e => setLimit(e.target.value)}>
        {[10, 25, 50, 100].map(n => <option key={n} value={n}>{n}</option>)}
      </select></label>
      <button type="submit" className="primary" disabled={busy}>Run Gap Hunter</button>
    </form>
    {busy && <Loading label="Calculating daily ranges…" />}
    <ErrorBanner error={error} />
    {result && <section className="card top-gainers-results" aria-label="Gap Hunter results" aria-live="polite">
      <div className="top-gainers-summary">
        <div className="gap-hunter-period">
          <strong>{formatDate(result.start)} – {formatDate(result.end)}</strong>
          {result.data_through && <small className="muted">Data through {formatDate(result.data_through)}</small>}
        </div>
        <div className="gap-hunter-meta muted">
          <span>{result.eligible.toLocaleString("en-IN")} eligible symbols</span>
          <span>{result.sessions.toLocaleString("en-IN")} usable sessions</span>
          {result.insufficient > 0 && <span>{result.insufficient.toLocaleString("en-IN")} below minimum</span>}
          {result.unreadable_sessions > 0 && <span>{result.unreadable_sessions.toLocaleString("en-IN")} files skipped</span>}
        </div>
      </div>
      {result.rows.length ? <div className="table-wrap"><table className="top-gainers-table">
        <thead><tr><th>Rank</th><th>Symbol</th><th className="num" title="25th percentile of daily ranges">25th-percentile range</th><th className="num" title="Standard deviation in percentage points">Variation (pp)</th>
          <th className="num">Median range</th><th className="num">Average range</th><th className="num">Valid sessions</th><th className="num">Cache coverage</th></tr></thead>
        <tbody>{result.rows.map(row => <tr key={row.symbol}>
          <td className="gainer-rank">{row.rank}</td><td className="gainer-symbol">{row.symbol}</td>
          <td className="num"><strong className="gap-hunter-score">{format.format(row.lower_quartile)}%</strong></td>
          <td className="num">{format.format(row.variation)}</td>
          <td className="num">{format.format(row.median)}%</td>
          <td className="num">{format.format(row.average)}%</td>
          <td className="num">{row.trading_days} / {result.sessions}</td>
          <td className="num">{format.format(row.coverage_pct)}%</td>
        </tr>)}</tbody>
      </table></div> : <p className="muted gap-hunter-empty">No symbols meet the minimum session count for this period.</p>}
    </section>}
    <details className="card">
      <summary>How Gap Hunter ranks stocks</summary>
      <p>Daily range is (high − low) ÷ low × 100. The 25th percentile takes the value at position 25% × valid sessions, rounded up, from the sorted daily ranges.</p>
      <p>Higher 25th percentile ranks first. Ties use lower variation (population standard deviation in percentage points), then higher median range, then alphabetical symbol.</p>
      <p>Coverage compares a symbol’s valid sessions with usable cached sessions in the selected period.</p>
    </details>
  </section>;
}
