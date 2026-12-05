import { useMemo, useState } from "react";
import { api } from "../api.js";
import { useApi } from "../useApi.js";
import { ErrorBanner, Loading } from "./Status.jsx";

const marketOpen = 9 * 60 + 15;
const count = value => value.toLocaleString("en-IN");
const percent = value => value.toFixed(2) + "%";
const result = (n, total) => `${count(n)} of ${count(total)} (${percent(100 * n / total)})`;
const checkpoints = [1, 2, 3, 5, 10, 15, 30, 60, 375];
const pageSize = 10;

function time(offset) {
  const minutes = marketOpen + offset;
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}

function Table({ title, headers, children, note }) {
  return <section className="card top-gainers-results">
    <h3 className="time-analysis-title">{title}</h3>
    <div className="table-wrap" tabIndex={0} role="region" aria-label={title}>
      <table className="top-gainers-table time-analysis-table" aria-label={title}>
        <thead><tr>{headers.map((header, i) =>
          <th key={header} scope="col" className={i ? "num" : ""}>{header}</th>)}</tr></thead>
        <tbody>{children}</tbody>
      </table>
    </div>
    {note && <p className="muted top-gainers-footnote">{note}</p>}
  </section>;
}

function WindowRanking({ data }) {
  const [start, setStart] = useState("0");
  const [metric, setMetric] = useState("below");
  const [page, setPage] = useState(1);
  const rows = useMemo(() => {
    const ranked = [];
    data.below.forEach((below, end) => {
      const first = start === "any" ? 0 : Number(start);
      const last = start === "any" ? end : Math.min(end, first);
      for (let i = first; i <= last; i++) {
        ranked.push({ start: i, end, below, touch: data.window_touches[end][i],
          close: data.window_closes[end][i] });
      }
    });
    return ranked.sort((a, b) => b[metric] - a[metric] || a.end - b.end || a.start - b.start);
  }, [data, start, metric]);
  const pages = Math.ceil(rows.length / pageSize);
  return <div className="time-analysis-ranking">
    <div className="time-analysis-controls">
      <label>Window start (IST)
        <select value={start} onChange={e => { setStart(e.target.value); setPage(1); }}>
          <option value="any">All starts</option>
          {data.below.map((_, i) => <option key={i} value={i}>{time(i)}</option>)}
        </select>
      </label>
      <label>Rank by
        <select value={metric} onChange={e => { setMetric(e.target.value); setPage(1); }}>
          <option value="below">Close below 09:15 open</option>
          <option value="touch">Dip below 09:15 open within window</option>
          <option value="close">Close below window’s own open</option>
        </select>
      </label>
    </div>
    <Table title="Ranked time windows" headers={["Window (IST)", "Close below 09:15 open", "Dipped below 09:15 open in window", "Close below window open"]}>
      {rows.slice((page - 1) * pageSize, page * pageSize).map(row =>
        <tr key={row.start + "-" + row.end}><td>{time(row.start)}–{time(row.end + 1)}</td>
          {["below", "touch", "close"].map(key => <td className="num" key={key}>
            {key === metric ? <strong>{result(row[key], data.total)}</strong> : result(row[key], data.total)}
          </td>)}</tr>)}
    </Table>
    <div className="time-analysis-controls">
      <span className="muted">{count(rows.length)} windows</span>
      <label>Page of {count(pages)}
        <input key={[page, start, metric].join("|")} type="number" min="1" max={pages}
          defaultValue={page} onBlur={e => {
            const value = Math.max(1, Math.min(pages, Math.trunc(Number(e.target.value)) || 1));
            e.target.value = String(value);
            setPage(value);
          }} onKeyDown={e => { if (e.key === "Enter") e.currentTarget.blur(); }} />
      </label>
      <button type="button" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
      <button type="button" disabled={page === pages} onClick={() => setPage(page + 1)}>Next</button>
    </div>
  </div>;
}

function TimingTables({ data }) {
  const total = data.total;
  const best = Math.max(...data.below);
  const bestTimes = data.below.flatMap((v, i) => v === best ? [time(i + 1)] : []);
  return <>
    <p className="time-analysis-coverage"><strong>{count(total)} of {count(data.eligible)} stock-days</strong> had
      all 375 verified minute candles · {data.start} to {data.end} · IST. Recorded zero-volume bars are included.</p>
    <Table title="Drop from the 09:15 open" headers={["Time from open", "Average drop", "Median drop", "Reached 1% below", "Reached 2% below"]}
      note="Each drop is measured to the lowest recorded price by the cutoff. A stock-day with no dip contributes zero. Target counts are price touches.">
      {data.drops.map(row => <tr key={row.minutes}><td>{row.minutes} min · {time(row.minutes)}</td>
        <td className="num"><strong>{percent(row.mean)}</strong></td><td className="num">{percent(row.median)}</td>
        <td className="num">{result(row.one, total)}</td><td className="num">{result(row.two, total)}</td></tr>)}
    </Table>
    <Table title="Dipped during the window or closed below the open" headers={["Cutoff (IST)", "Dipped at least once since 09:15", "First dip in final minute", "Closed below open at cutoff"]}
      note={`Highest close-below-open rate: ${result(best, total)} at ${bestTimes[0]} IST${bestTimes.length > 1 ? ` (earliest of ${bestTimes.length} tied cutoffs)` : ""}.`}>
      {checkpoints.map(m => <tr key={m}><td>{time(m)} · {m} min</td>
        <td className="num">{result(data.dipped[m - 1], total)}</td>
        <td className="num">{result(data.dipped[m - 1] - (data.dipped[m - 2] ?? 0), total)}</td>
        <td className="num">{result(data.below[m - 1], total)}</td></tr>)}
    </Table>
    <WindowRanking data={data} />
  </>;
}

function TimeResults({ cap, gap, period }) {
  const { data, loading, error, reload } = useApi(() => api.coreTimeAnalysis({ cap, gap, period }));
  if (loading) return <Loading label="Reading verified time windows…" />;
  if (error) return <ErrorBanner error={error} onRetry={reload} />;
  if (!data?.available) return <p className="muted">The local one-minute archive is incomplete.</p>;
  if (!data.total) return <p className="muted">0 of {count(data.eligible)} qualifying stock-days have a complete verified session for these filters.</p>;
  return <TimingTables data={data} />;
}

export default function TimeAnalysis({ cap }) {
  const [visited, setVisited] = useState(false);
  const [gap, setGap] = useState("5-10");
  const [period, setPeriod] = useState("all");
  return <details className="core-report-group" onToggle={e => { if (e.currentTarget.open) setVisited(true); }}>
    <summary id="time-analysis"><span>Time Analysis</span><span className="core-report-count">09:15–15:30 IST</span></summary>
    {visited && <div className="core-report-children time-analysis">
      <div className="time-analysis-controls">
        <label>Next-session opening gap
          <select value={gap} onChange={e => setGap(e.target.value)}>
            <option value="5-10">Above 5% and below 10%</option><option value="1-20">Above 1% and below 20%</option>
            <option value="1-2">Above 1% and below 2%</option>
          </select>
        </label>
        <label>Trading period
          <select value={period} onChange={e => setPeriod(e.target.value)}>
            <option value="all">All years</option><option value="pre2026">Through 2025</option>
            <option value="2026">2026 only</option>
          </select>
        </label>
      </div>
      <p className="muted time-analysis-context">Uses the Core market cap selection and compares all time frames using both lows and closes.</p>
      <TimeResults key={[cap, gap, period].join("|")} cap={cap} gap={gap} period={period} />
    </div>}
  </details>;
}
