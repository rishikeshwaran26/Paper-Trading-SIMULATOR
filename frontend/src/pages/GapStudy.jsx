import { useEffect, useRef, useState } from "react";
import { createChart, CandlestickSeries } from "lightweight-charts";
import { api } from "../api.js";
import GapEvaluation from "../components/GapEvaluation.jsx";
import ShortReplayStudy from "../components/ShortReplayStudy.jsx";

const pct = x => Number.isFinite(x) ? x.toFixed(2) + "%" : "—";
const id = e => e.symbol + "/" + e.day;
function median(values) {
  const a = [...values].sort((x,y) => x-y);
  return a.length ? (a[Math.floor(a.length/2)] + a[Math.floor((a.length-1)/2)])/2 : null;
}

function Chart({ detail }) {
  const host = useRef(null);
  useEffect(() => {
    if (!detail?.bars?.length) return;
    const chart = createChart(host.current, {autoSize:true, timeScale:{ timeVisible:true, secondsVisible:false }});
    const series = chart.addSeries(CandlestickSeries);
    series.setData(detail.bars.map(b => ({...b,time:b.time+19800})));
    if (detail.status === "Verified") {
      for (const p of [0,1,2,3]) series.createPriceLine({price:detail.opening*(1-p/100),color:"#67778a",lineWidth:1,title:p ? "−"+p+"%" : "Open"});
    }
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [detail]);
  return <div ref={host} style={{height:320}}/>;
}

export default function GapStudy() {
  const [start,S] = useState("2026-02-23"), [end,E] = useState("2026-02-27");
  const [scan,setScan] = useState(null), [details,D] = useState({}), [selected,select] = useState("");
  const [busy,B] = useState(""), [error,err] = useState(""), [group,G] = useState("signal");
  const [cost,C] = useState("0.10"), [cut,K] = useState("2026-02-26");
  const stop = useRef(false);
  useEffect(() => () => { stop.current = true; }, []);
  async function run() {
    B("Scanning"); err(""); setScan(null); D({}); select("");
    try { setScan(await api.gapStudy(start,end)); } catch(e) {err(e.message);} finally {B("");}
  }
  const events = (scan?.events || []).filter(e => e.signal === (group === "signal"));
  async function load(rows, single=false) {
    stop.current = false;
    err("");
    try {
      for (const e of rows) {
        if (stop.current) break;
        const key=id(e);
        if(single) select(key);
        if(details[key] && !details[key].failed) continue;
        B("Loading "+key);
        try {
          const value=await api.gapSession(e.symbol,e.day);
          D(prev => ({...prev,[key]:value}));
        } catch(ex) { D(prev => ({...prev,[key]:{status:ex.message,failed:true}})); }
      }
    } finally {B("");}
  }
  const verified = events.filter(e => details[id(e)]?.status === "Verified");
  const selectedData = details[selected];
  const stats = (title,rows) => <tr key={title}><td>{title}</td><td>{rows.length}</td><td>{pct(median(rows.map(e => e.drop)))}</td><td>{pct(rows.length ? rows.filter(e => e.drop >= 2).length*100/rows.length : null)}</td></tr>;
  return <section><h1>Opening gap study</h1>
    <ShortReplayStudy/>
    <GapEvaluation/>
    <h2>Explore a date range</h2>
    <p>Find NSE equities that reached 15–20% above their previous close and opened more than 5% above their close in the following trading session. Dates select the gap session.</p>
    <label>From <input type="date" value={start} onChange={e=>S(e.target.value)}/></label>{" "}
    <label>Through <input type="date" value={end} onChange={e=>E(e.target.value)}/></label>{" "}
    <button disabled={!!busy} onClick={run}>Scan sessions</button>
    {error && <p role="alert">{error}</p>}
    {scan && <><p>{scan.missing.length ? "Incomplete session pairs ending on "+scan.missing.join(", ") : "Daily files available for every session pair in range."}</p>
      <table><thead><tr><th>Opening gap above 5%</th><th>Events</th><th>Median open-to-low drop</th><th>Reached 2% drop</th></tr></thead><tbody>
        {stats("Prior rally 15–20%",scan.events.filter(e=>e.signal))}
        {stats("Other prior moves",scan.events.filter(e=>!e.signal))}
      </tbody></table>
      <h2>Minute analysis</h2>
      <select aria-label="Event group" disabled={!!busy} value={group} onChange={e=>{G(e.target.value);select("");}}><option value="signal">Prior rally 15–20%</option><option value="comparison">Other prior moves</option></select>{" "}
      <button disabled={!!busy || !events.length} onClick={()=>load(events)}>Analyze this group</button>{" "}
      {busy && <button onClick={()=>{stop.current=true;}}>Stop after session</button>}
      <p role="status">{busy || (verified.length+" of "+events.length+" events verified against daily open, high and low.")}</p>
      <p>Archive candle times are IST. Missing minutes may affect timing. Target rates use verified sessions. The first observed touch can be later than the actual touch.</p>
      <table><thead><tr><th>Drop from open</th>{["09:30","10:00","11:00","Close"].map(t=><th key={t}>By {t}</th>)}</tr></thead><tbody>
        {[1,2,3].map(p=><tr key={p}><td>{p}%</td>{["09:30","10:00","11:00","15:30"].map(t=><td key={t}>{verified.filter(e=>{const hit=details[id(e)].hits[p];return hit && hit<t;}).length}/{verified.length}</td>)}</tr>)}
      </tbody></table>
      <h3>Short entries held for 30 minutes</h3>
      <p>Fixed-time entries use that minute’s open. The reversal entry uses the next available open after a complete red five-minute candle. Exits require a candle at the exact exit minute.</p>
      <label>Round-trip cost (%) <input type="number" min="0" step="0.01" value={cost} onChange={e=>C(e.target.value)}/></label>{" "}
      <label>Holdout starts <input type="date" value={cut} onChange={e=>K(e.target.value)}/></label>
      <table><thead><tr><th>Entry</th><th>Period</th><th>Trades</th><th>Net wins</th><th>Median net return</th></tr></thead><tbody>
        {["09:20","09:30","First red 5m"].flatMap(rule=>["Earlier","Holdout"].map(period=>{
          const vals=verified.filter(e=>cut && (e.day<cut)===(period==="Earlier")).map(e=>details[id(e)].returns[rule]).filter(Number.isFinite).filter(()=>cost!=="" && Number(cost)>=0).map(v=>v-Number(cost));
          return <tr key={rule+period}><td>{rule}</td><td>{period}</td><td>{vals.length}</td><td>{pct(vals.length ? vals.filter(v=>v>0).length*100/vals.length : null)}</td><td>{pct(median(vals))}</td></tr>;
        }))}
      </tbody></table>
      {selectedData && <section><h3>{selected} · 1 minute · IST</h3><p>{selectedData.status} · {selectedData.bars?.length || 0} observed candles</p>{selectedData.bars?.length>0 && <Chart detail={selectedData}/>}</section>}
      <h3>Events ({events.length})</h3><div style={{overflowX:"auto"}}><table><thead><tr>{["Equity","Rally session","Gap session","Rally","Gap","Open","Low","Drop","Low time IST","Upside from open","Minute data"].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>
      {events.map(e=><tr key={id(e)}><td><button disabled={!!busy} onClick={()=>load([e],true)}>{e.symbol}</button></td><td>{e.prior}</td><td>{e.day}</td><td>{pct(e.rally)}</td><td>{pct(e.gap)}</td><td>{e.opening}</td><td>{e.low}</td><td>{pct(e.drop)}</td><td>{details[id(e)]?.lowTime || "—"}</td><td>{pct((e.high/e.opening-1)*100)}</td><td>{details[id(e)]?.status || "Pending"}</td></tr>)}</tbody></table></div>
    </>}</section>;
}
