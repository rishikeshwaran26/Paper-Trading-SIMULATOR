import { useApi } from "../useApi.js";
import { api } from "../api.js";
import { ErrorBanner, Loading } from "../components/Status.jsx";
import { Link } from "react-router-dom";

const percent = new Intl.NumberFormat("en-IN", {
  style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2,
});

export default function DashboardPage() {
  const today = new Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Kolkata"}).format(new Date());
  const year = today.slice(0, 4);
  const monthStart = `${today.slice(0, 7)}-01`;
  const yearStart = `${year}-01-01`;
  const yearly = useApi(() => api.topGainers({start: yearStart, end: today, limit: 5}), [yearStart, today], {refreshMs: 300_000});
  const monthly = useApi(() => api.topGainers({start: monthStart, end: today, limit: 5, baseline: "previous"}), [monthStart, today], {refreshMs: 300_000});
  const latest = useApi(() => api.latestMovers(), [], {refreshMs: 300_000});

  return (
    <div className="page">
      <div className="dashboard-heading"><div><h1>Market movers</h1><p className="muted">Top NSE equity movements for the current year, month, and latest completed session.</p></div><Link className="dashboard-analysis-link" to="/analysis/top-gainers">Open full analysis <span aria-hidden="true">↗</span></Link></div>
      <div className="dashboard-charts">
        <MoverChart title={`Top 5 · ${year}`} subtitle={`Year to date · data through ${yearly.data?.data_through || "—"}`} state={yearly} />
        <MoverChart title="Top 5 · This month" subtitle={`Month to date · data through ${monthly.data?.data_through || "—"}`} state={monthly} />
        <MoverChart title="Top 5 · Latest session" subtitle={`Latest completed NSE session · ${latest.data?.date || "—"}`} state={latest} daily />
      </div>
    </div>
  );
}

function MoverChart({title, subtitle, state, daily = false}) {
  const rows = state.data?.rows || [];
  const values = rows.map(row => row.change_pct);
  const magnitude = Math.max(1, ...values.map(Math.abs));
  const unit = 10 ** Math.floor(Math.log10(magnitude / 3));
  const step = Math.ceil(magnitude / (3 * unit)) * unit;
  const upper = Math.max(step, Math.ceil(Math.max(0, ...values) / step) * step);
  const lower = Math.floor(Math.min(0, ...values) / step) * step;
  const position = value => (value - lower) / (upper - lower) * 100;
  const baseline = position(0);
  const ticks = Array.from({length: Math.round((upper - lower) / step) + 1}, (_, index) => lower + index * step);
  return <section className="card mover-card">
    <div className="mover-card-head"><div><h2>{title}</h2><span className="muted">{subtitle}</span></div><Link to="/analysis/top-gainers" aria-label={`View ${title} analysis`}>View ↗</Link></div>
    {state.loading && !state.data && <Loading label="Loading market data…" />}
    <ErrorBanner error={state.error} onRetry={state.reload} />
    {rows.length ? <div className="mover-chart" role="group" aria-label={`${title} percentage change`}>
      <div className="mover-gridlines" aria-hidden="true">
        {ticks.map(tick => <div key={tick} className={tick === 0 ? "mover-zero" : ""} style={{bottom: `${position(tick)}%`}}>
          <span>{percent.format(tick / 100)}</span>
        </div>)}
      </div>
      <div className="mover-columns">
        {rows.map(row => {
          const change = row.change_pct;
          const end = position(change);
          const label = percent.format(change / 100);
          return <Link className="mover-column" key={row.symbol}
            to={`/backtest/chart/${encodeURIComponent(row.symbol)}`}
            aria-label={`${row.symbol}, ${label}. Open stock chart.`} title={`${row.symbol} · ${label}`}>
            <span className="mover-plot" aria-hidden="true">
              <span className={`mover-bar ${change < 0 ? "down" : ""}`}
                style={{bottom: `${Math.min(baseline, end)}%`, height: `${Math.abs(end - baseline)}%`}} />
              <strong className={`mover-value ${change < 0 ? "neg" : change > 0 ? "pos" : ""}`}
                style={{bottom: `${Math.max(baseline, end)}%`}}>{label}</strong>
            </span>
            <span className="mover-symbol">{row.symbol}</span>
          </Link>;
        })}
      </div>
    </div> : !state.loading && !state.error && <p className="muted mover-empty">No cached NSE data for this period yet.</p>}
    {daily && rows.length > 0 && <p className="mover-footnote muted">Daily change is measured from the previous close to the session close.</p>}
  </section>;
}
