import { useEffect, useState } from "react";
import { api } from "../api.js";

const percent = x => x == null ? "—" : x.toFixed(2) + "%";
function rate(hits, total) {
  return total ? percent(100*hits/total) : "—";
}

function HoldoutDecision({rule, decision}) {
  if (!decision) return <p>Insufficient holdout results for a decision.</p>;
  const choices = {
    paper: "Advance the selected rule to paper trading. Check short availability and achievable entry and exit prices.",
    broader: "Investigate the broader gap-up pattern. The comparison group earned more with the same entry.",
    stop: "Stop testing this entry on the same holdout. Its estimated net return is non-positive.",
    inconclusive: "Keep the rule frozen. The holdout evidence is insufficient to advance it to paper trading."
  };
  return <section><h3>Holdout decision</h3><p><strong>{choices[decision.action]}</strong></p>
    <p>{rule} entry, 30-minute hold. Rally group: {decision.counts[0]} trades across {decision.dates[0]} dates.
      {" "}Other gaps: {decision.counts[1]} trades across {decision.dates[1]} dates.</p>
    {decision.means && <p>Mean net return: {percent(decision.means[0])} for the rally group and {percent(decision.means[1])} for other gaps.
      {" "}Difference: {decision.difference.toFixed(3)} percentage points.</p>}
    {decision.signalInterval && <p>Approximate 95% interval for rally-group net return: {decision.signalInterval.map(percent).join(" to ")}.
      {" "}For its advantage over other gaps: {decision.edgeInterval.map(v=>v.toFixed(3)).join(" to ")} percentage points.</p>}
    <small>Intervals group trades by session and require at least 30 dates per group. Paper testing requires both lower bounds to exceed zero.</small>
  </section>;
}

export default function GapEvaluation() {
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);
  useEffect(() => {
    let active = true, timer;
    async function poll() {
      try {
        const result = await api.gapEvaluation();
        if (active) { setJob(result); setError(""); }
      } catch(e) { if (active) setError(e.message); }
      if (active) timer = setTimeout(poll, 4000);
    }
    poll();
    return () => { active = false; clearTimeout(timer); };
  }, []);
  async function run() {
    setStarting(true);
    try { setJob(await api.gapEvaluation(true)); setError(""); }
    catch(e) {setError(e.message);}
    finally {setStarting(false);}
  }
  const report = job?.report;
  async function exportEvents() {
    try {
      const url = URL.createObjectURL(await api.gapEvaluationEvents());
      const link = document.createElement("a");
      link.href = url;
      link.download = "gap-study-events.csv";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch(e) { setError(e.message); }
  }
  return <section className="card"><h2>Full-market evaluation</h2>
    <p>January 2022 – November 2026. The first run downloads 13.76 GB of historical minute data. Completed files are reused on restart.</p>
    <p>Choose the highest mean net return in 2022–2024 among three 30-minute short entries. Evaluate that rule on 2025–2026, keeping February 23–27, 2026 separate. Each trade includes 0.10% round-trip costs and 0.10% round-trip slippage.</p>
    <button disabled={starting || !job || job.state==="running"} onClick={run}>{job?.state==="complete" ? "Recalculate evaluation" : "Run full evaluation"}</button>
    <p role="status">{job?.message}</p>{error && <p role="alert">{error}</p>}
    {report && <><h3>Results</h3>
      <HoldoutDecision rule={report.rule} decision={report.decision}/>
      <button onClick={exportEvents}>Download event results</button>
      <p>Development-selected entry: <strong>{report.rule || "No eligible trades"}</strong>. {report.missing.length} unresolved daily session pairs.</p>
      {report.missing.length>0 && <details><summary>Missing session dates</summary>{report.missing.join(", ")}</details>}
      <p>Timing uses sessions with 375 validated one-minute bars. Target columns show the share touching each drop anytime, the share touching it in the opening minute, and the median rise before the touch candle. Within-minute price order is unknown.</p>
      <div style={{overflowX:"auto"}}><table><thead><tr>{["Period","Group","Events","Usable","Median drop","1% target","2% target","3% target","09:20 net","09:30 net","First red 5m net"].map(k=><th key={k}>{k}</th>)}</tr></thead>
      <tbody>{report.rows.map(r=><tr key={r.phase+String(r.signal)}><td>{r.phase}</td><td>{r.signal?"Rally + gap":"Other gaps"}</td><td>{r.events}</td>
      <td><details><summary>{r.usable}/{r.events}</summary>{Object.entries(r.coverage).map(([s,n])=><div key={s}>{s}: {n}</div>)}</details></td>
      <td>{percent(r.medianDrop)}</td>{["1","2","3"].map(p=><td key={p}>{rate(r.targets[p].hits,r.usable)}<br/>Opening {rate(r.targets[p].opening,r.usable)}<br/>Prior rise {percent(r.targets[p].priorRise)}</td>)}
      {["09:20","09:30","First red 5m"].map(k=>{const t=r.trades[k]; return <td key={k}><strong>{percent(t.mean)}</strong> mean<br/>{percent(t.median)} median<br/>{t.count} trades · {rate(t.wins,t.count)} wins</td>;})}</tr>)}</tbody></table></div>
    </>}
  </section>;
}
