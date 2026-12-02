import { useState } from "react";
import { api } from "../api.js";
import { ErrorBanner } from "../components/Status.jsx";
import GapHunter from "./GapHunter.jsx";

const currentYear = new Date().getFullYear();
const asDate = value => new Date(value + "T00:00:00");
const prettyDate = value => new Intl.DateTimeFormat("en-IN", {dateStyle: "medium"}).format(asDate(value));
const price = value => Number(value).toLocaleString("en-IN", {style: "currency", currency: "INR", maximumFractionDigits: 2});

export default function TopGainersPage() {
  const [period, setPeriod] = useState("year");
  const [year, setYear] = useState(currentYear - 1);
  const [month, setMonth] = useState(1);
  const [start, setStart] = useState(`${currentYear - 1}-01-01`);
  const [end, setEnd] = useState(`${currentYear - 1}-12-31`);
  const [cap, setCap] = useState("all");
  const [limit, setLimit] = useState(25);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  function dates() {
    if (period === "year") return [`${year}-01-01`, `${year}-12-31`];
    if (period === "month") {
      const lastDay = new Date(Number(year), Number(month), 0).getDate();
      return [`${year}-${String(month).padStart(2, "0")}-01`, `${year}-${String(month).padStart(2, "0")}-${lastDay}`];
    }
    return [start, end];
  }

  async function run(event) {
    event.preventDefault(); setBusy(true); setError(null); setResult(null);
    const [from, through] = dates();
    try {
      const params = period === "overall" ? {period, cap, limit} : {start: from, end: through, cap, limit};
      setResult(await api.topGainers(params));
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return <div className="page">
    <h1>Top Percentage Gainers</h1>
    <p className="muted">NSE equities ranked by first available close to last available close in the selected period.</p>
    <form className="card top-gainers-filters" onSubmit={run}>
      <label>Period<select value={period} onChange={e => setPeriod(e.target.value)}><option value="overall">Overall</option><option value="year">Year</option><option value="month">Month</option><option value="range">Date range</option></select></label>
      {period !== "range" && period !== "overall" && <label>Year<input type="number" min="1990" max={currentYear} value={year} onChange={e => setYear(e.target.value)} required /></label>}
      {period === "month" && <label>Month<select value={month} onChange={e => setMonth(e.target.value)}>{Array.from({length: 12}, (_, i) => <option key={i + 1} value={i + 1}>{new Intl.DateTimeFormat("en", {month: "long"}).format(new Date(2020, i, 1))}</option>)}</select></label>}
      {period === "range" && <><label>Start date<input type="date" value={start} onChange={e => setStart(e.target.value)} required /></label><label>End date<input type="date" value={end} onChange={e => setEnd(e.target.value)} required /></label></>}
      <label>Market cap<select value={cap} onChange={e => setCap(e.target.value)}><option value="all">All</option><option value="large">Large</option><option value="mid">Mid</option><option value="small">Small</option></select></label>
      <label>Top results<select value={limit} onChange={e => setLimit(e.target.value)}>{[10, 25, 50, 100].map(n => <option key={n} value={n}>{n}</option>)}</select></label>
      <button className="primary" type="submit" disabled={busy}>{busy ? "Calculating…" : "Show gainers"}</button>
    </form>
    <ErrorBanner error={error} />
    {result && <section className="card top-gainers-results">
      <div className="top-gainers-summary"><strong>{prettyDate(result.start)} – {prettyDate(result.end)}</strong><span className="muted">{result.eligible.toLocaleString("en-IN")} stocks qualify · {result.sessions.toLocaleString("en-IN")} cached sessions</span></div>
      {result.rows.length ? <div className="table-wrap"><table className="top-gainers-table"><thead><tr><th>Rank</th><th>Symbol</th><th>Start date</th><th className="num">Start close</th><th>End date</th><th className="num">End close</th><th className="num">Change %</th><th className="num">Trading days</th></tr></thead><tbody>
        {result.rows.map(row => <tr key={row.symbol}><td className="gainer-rank">{row.rank}</td><td className="gainer-symbol">{row.symbol}</td><td>{prettyDate(row.start_date)}</td><td className="num">{price(row.start_close)}</td><td>{prettyDate(row.end_date)}</td><td className="num">{price(row.end_close)}</td><td className="num gainer-change">+{row.change_pct.toFixed(2)}%</td><td className="num">{row.trading_days}</td></tr>)}
      </tbody></table></div> : <p className="muted">No stocks match these filters in the cached NSE data.</p>}
      <p className="muted top-gainers-footnote">Percentage change = (end close − start close) ÷ start close × 100. Dates use available NSE sessions in the local bhavcopy cache.</p>
    </section>}
    <GapHunter />
  </div>;
}
