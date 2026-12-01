import { useEffect, useState } from "react";
import { api } from "../api.js";
import ShortSessionChart from "./ShortSessionChart.jsx";
import "./shortStudy.css";

const count = value => Number.isFinite(value) ? value.toLocaleString("en-IN") : "—";
const pct = value => Number.isFinite(value) ? value.toFixed(2) + "%" : "—";
const ratio = (a,b) => b ? pct(100*a/b) : "—";

function EventBrowser() {
  const [group,setGroup] = useState("signal");
  const [period,setPeriod] = useState("2026");
  const [symbol,setSymbol] = useState("");
  const [offset,setOffset] = useState(0);
  const [page,setPage] = useState(null);
  const [error,setError] = useState("");
  const [selected,setSelected] = useState("");
  const limit = 30;
  useEffect(()=>{
    let active = true;
    setPage(null);
    setError("");
    const timer = setTimeout(()=>{
      api.shortStudyEvents({period,group,symbol:symbol.trim().toUpperCase(),offset,limit}).then(data=>{
        if(active) setPage(data);
      }).catch(e=>{ if(active) setError(e.message); });
    },150);
    return ()=>{active=false; clearTimeout(timer);};
  },[group,period,symbol,offset]);
  function change(setter,value) {
    setOffset(0);
    setSelected("");
    setter(value);
  }
  const name = event=>event.day+" "+event.symbol;
  const event = page?.items.find(item=>name(item)===selected);
  return <section><h3>Replay a stock session</h3>
    <div className="short-controls">
      <label>Period <select value={period} onChange={e=>change(setPeriod,e.target.value)}><option value="2026">2026 test</option><option value="development">Through 2025</option></select></label>
      <label>Group <select value={group} onChange={e=>change(setGroup,e.target.value)}><option value="signal">Your setup</option><option value="comparison">Other gaps above 5%</option></select></label>
      <label>Symbol <input value={symbol} onChange={e=>change(setSymbol,e.target.value)} placeholder="Search stocks"/></label>
    </div>
    {error && <p role="alert">{error}</p>}
    {!page && !error && <p role="status">Loading sessions…</p>}
    {page && (page.total===0 ? <p>No sessions matched these filters.</p> : <>
      <div className="short-controls">
        <label>Stock and date <select value={event ? selected : ""} onChange={e=>setSelected(e.target.value)}>
          <option value="">Choose a session</option>{page.items.map(item=><option key={name(item)} value={name(item)}>{name(item)}</option>)}</select></label>
        <span className="muted">{offset+1}–{Math.min(offset+limit,page.total)} of {count(page.total)}</span>
        <button disabled={!offset} onClick={()=>{setSelected("");setOffset(offset-limit);}}>Previous</button>
        <button disabled={offset+limit>=page.total} onClick={()=>{setSelected("");setOffset(offset+limit);}}>Next</button>
      </div>
      {event && <ShortSessionChart key={name(event)} event={event}/>}
    </>)}
  </section>;
}

function Comparison({report}) {
  const [exportError,setExportError] = useState("");
  const [exporting,setExporting] = useState(false);
  async function download() {
    setExporting(true);
    setExportError("");
    try {
      const url = URL.createObjectURL(await api.shortStudyExport());
      const link = document.createElement("a");
      link.href = url;
      link.download = "short-replay-events.csv";
      link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    } catch(e) { setExportError(e.message); }
    finally { setExporting(false); }
  }
  const test = report.rows.find(row=>row.phase==="2026 test" && row.signal);
  const selected = report.selected;
  return <>
    {selected && <section className="short-rule">
      <h3>{report.qualified ? "Training-selected rule" : "Exploratory rule"}</h3>
      <strong>{selected.label}</strong><span>Target {selected.target}% below entry · Stop {selected.stop}% above entry</span>
      {!report.qualified && <p>No training configuration met all selection criteria.</p>}
    </section>}
    {!selected && <p>The development period had insufficient eligible trades to select a rule.</p>}
    {test && selected && <div className="summary-row">
      {[["2026 trades",count(test.count)],["Target reached first",pct(test.targetRate)],["Profitable after costs",pct(test.winRate)],["Average net return",pct(test.mean)]].map(([label,value])=><div className="stat" key={label}><div className="stat-label">{label}</div><div className="stat-value">{value}</div></div>)}
    </div>}
    <h3>Performance by period</h3>
    <div className="table-wrap"><table className="table"><thead><tr>{["Period","Group","Eligible sessions","Verified sessions","Trades","Target first","Net wins","Mean net","Median net","Mean hold"].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>
      {report.rows.map(r=><tr key={r.phase+String(r.signal)}><td>{r.phase}</td><td>{r.signal?"Your setup":"Other gaps"}</td><td>{count(r.events)}</td>
      <td><details><summary>{count(r.usable)} sessions</summary>{Object.entries(r.coverage || {}).map(([label,n])=><p key={label}>{label} · {count(n)}</p>)}</details></td>
      <td><details><summary>{count(r.count)}</summary><p>Target {count(r.targets)} · stop {count(r.stops)} · ambiguous {count(r.ambiguous)} · time exit {count(r.timed)}</p></details></td>
      <td>{pct(r.targetRate)}</td><td>{pct(r.winRate)}</td><td><details><summary>{pct(r.mean)}</summary>
      <p>{count(r.tradeDates)} trading dates. {r.meanInterval ? "Approximate 95% interval "+r.meanInterval.map(pct).join(" to ")+", grouped by trading date." : "Too few dates to estimate the interval."}</p>
      </details></td><td>{pct(r.median)}</td><td>{Number.isFinite(r.meanHoldMinutes)?r.meanHoldMinutes.toFixed(1)+" min":"—"}</td></tr>)}
    </tbody></table></div>
    <p className="muted">Timing requires a verified session with all 375 regular-session minute bars. Win rates use triggered trades. Both-level touches within one candle use a stop fill. Returns include {report.cost}% round-trip costs and {report.slippage}% round-trip slippage.</p>
    <p>Entries use the minute open. For candle signals, the sell order follows the completed red candle. An open short is covered at 15:29 IST if neither level was reached earlier.</p>
    {!!report.missing?.length && <details><summary>Unresolved daily session pairs ({report.missing.length})</summary><p>{report.missing.join(", ")}</p></details>}
    <p>2026 includes the previously inspected February 23–27 week. Earlier research also examined 2026 in aggregate using timed exits.</p>
    <details className="short-details"><summary>Compare training rules ({report.development.length})</summary>
      <p>Selection favors the highest average net return among training rules with at least {report.minTrades} trades, a positive average net return and at least a {report.minTargetRate}% target-first rate.</p>
      <div className="table-wrap"><table className="table"><thead><tr>{["Training entry","Target","Stop","Trades","Target first","Net wins","Mean net"].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{report.development.map(row=><tr key={row.id}><td>{row.label}{row.id===selected?.id ? " · Selected":""}</td><td>{row.target}%</td><td>{row.stop}%</td><td>{count(row.count)}</td><td>{pct(row.targetRate)}</td><td>{pct(row.winRate)}</td><td>{pct(row.mean)}</td></tr>)}</tbody></table></div>
    </details>
    {!!report.dailyHistory?.length && <details className="short-details"><summary>Daily-only history · 2019–2021</summary>
      <p>Daily lows show whether prices fell from the open. These dates have no minute replay for entry or exit timing.</p>
      <div className="table-wrap"><table className="table"><thead><tr>{["Year","Available session pairs","Signals","Fell 1%","Fell 2%"].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{report.dailyHistory.map(row=><tr key={row.year}><td>{row.year}</td><td>{count(row.pairs)} / {count(row.calendarPairs)}</td><td>{count(row.signals)}</td><td>{ratio(row.dropOne,row.signals)}</td><td>{ratio(row.dropTwo,row.signals)}</td></tr>)}</tbody></table></div>
    </details>}
    {selected && <EventBrowser/>}
    <button disabled={exporting} onClick={download}>Download event results</button>
    {exportError && <p role="alert">{exportError}</p>}
  </>;
}

export default function ShortReplayStudy() {
  const [job,setJob] = useState(null);
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [revision,setRevision] = useState(0);
  useEffect(()=>{
    let active = true, timer;
    async function refresh() {
      try {
        const value = await api.shortStudy();
        if (!active) return;
        setJob(value); setError("");
        if (value.state==="running") timer=setTimeout(refresh,3500);
      } catch(e) {if(active) setError(e.message);}
    }
    refresh();
    return ()=>{active=false; clearTimeout(timer);};
  },[revision]);
  async function run() {
    setBusy(true); setError("");
    try { setJob(await api.shortStudy(true)); setRevision(x=>x+1); }
    catch(e) {setError(e.message);}
    finally {setBusy(false);}
  }
  return <section className="card short-study">
    <div className="short-heading"><h2>Short-sale target and stop replay</h2><button disabled={busy || job?.state==="running"} onClick={run}>{job?.state==="complete"?"Recalculate":"Run replay"}</button></div>
    <p>Search for a 15–20% intraday rally followed by an opening gap above 5% in the next trading session. Train on minute candles from January 2022 through December 2025. Apply the selected entry, target and stop unchanged from January through November 13, 2026.</p>
    {error && <p role="alert">{error}</p>}
    {job?.state!=="complete" && <p role="status">{job?.message || (!job && !error ? "Loading replay results…" : "")}</p>}
    {job?.state==="complete" && job.report && <Comparison report={job.report}/>}
  </section>;
}
