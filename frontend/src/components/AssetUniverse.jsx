import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";

const number = value => value.toLocaleString("en-IN");
const formatDate = value => new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium", timeZone: "Asia/Kolkata"
}).format(new Date(value.length === 10 ? value + "T00:00:00+05:30" : value));
const today = () => new Intl.DateTimeFormat("sv-SE", {timeZone: "Asia/Kolkata"}).format(new Date());

const sections = [
  ["equity", "Equity"], ["etfs", "ETFs"], ["funds", "Mutual funds"],
  ["derivatives", "NSE futures and options"], ["sectors", "Equity sectors"],
  ["SME shares", "SME shares"], ["Listed closed-end fund units", "Listed closed-end fund units"],
  ["REITs", "REITs"], ["InvITs", "InvITs"], ["Debt securities", "Debt securities"],
  ["Preference shares", "Preference shares"], ["Warrants", "Warrants"],
  ["Depository receipts", "Depository receipts"]
];

function InventoryCard({entry, label, failed}) {
  const visibleRows = label === "NSE futures and options" ? 4 : label === "Equity sectors" ? 2 : 1;
  return <article className="card report-source">
    <h2>{entry?.title || label}</h2>
    {!entry ? <p className="muted">{failed ? "Source unavailable. No saved counts." : "Awaiting first download."}</p> : <>
      <p className="muted report-note">
        {entry.asOf ? "Data as of " + formatDate(entry.asOf) + " · " : ""}
        {"Saved " + formatDate(entry.downloadedAt)}
        {failed && " · Refresh failed"}
      </p>
      <dl className="kv report-kv">
        {entry.metrics.slice(0, visibleRows).map(({label, count}) =>
          <div key={label}><dt>{label}</dt><dd><strong>{number(count)}</strong></dd></div>)}
      </dl>
      <details className="report-source-details">
        <summary>Source and details</summary>
        <dl className="kv report-kv">
          {entry.metrics.slice(visibleRows).map(({label, count}) =>
            <div key={label}><dt>{label}</dt><dd>{number(count)}</dd></div>)}
        </dl>
        {entry.note && <p className="muted">{entry.note}</p>}
        <a className="report-source-link" href={entry.source} target="_blank" rel="noreferrer">Official source</a>
      </details>
    </>}
  </article>;
}

export default function AssetUniverse() {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const mounted = useRef(false);
  const refresh = useCallback(async (force = false) => {
    setBusy(true);
    setMessage("");
    try {
      const next = await api.refreshAssetUniverse(force);
      if (mounted.current) {
        setData(next);
        if (next.busy) setMessage("A refresh is already running. Reopen this section to read its results.");
      }
    } catch (error) {
      if (mounted.current) setMessage(error.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    let active = true;
    api.assetUniverse().then(saved => {
      if (!active) return;
      setData(saved);
      if (navigator.onLine && saved.attemptedAt?.slice(0, 10) !== today()) refresh();
    }).catch(error => { if (active) setMessage(error.message); });
    return () => { active = false; mounted.current = false; };
  }, [refresh]);

  return <>
    <div className="row report-universe-controls">
      <button type="button" disabled={busy} onClick={() => refresh(true)}>Refresh counts</button>
      <span className="muted" role="status">{busy ? "Downloading source files…" : message ||
        (data?.attemptedAt ? "Last checked " + formatDate(data.attemptedAt) : "")}</span>
    </div>
    {data && <section className="report-sources" aria-label="Market counts">
      {sections.map(([key, label]) => <InventoryCard key={key} label={label}
        entry={data.sources[key]} failed={data.failed.includes(key)} />)}
    </section>}
  </>;
}
