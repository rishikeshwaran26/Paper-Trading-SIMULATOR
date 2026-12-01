import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";

const number = value => Number(value || 0).toLocaleString("en-IN");
const formatDate = value => value ? new Intl.DateTimeFormat("en-IN", {dateStyle: "medium", timeZone: "Asia/Kolkata"}).format(new Date(value.length === 10 ? value + "T00:00:00+05:30" : value)) : "Unavailable";

export default function MarketCapClassification() {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const mounted = useRef(false);

  const refresh = useCallback(async () => {
    setBusy(true); setMessage("");
    try {
      const next = await api.refreshMarketCapReport();
      if (mounted.current) setData(next);
    } catch (error) {
      if (mounted.current) setMessage(error.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    api.marketCapReport().then(saved => {
      if (!mounted.current) return;
      setData(saved);
      if (!saved?.generatedAt && navigator.onLine) refresh();
    }).catch(error => { if (mounted.current) setMessage(error.message); });
    return () => { mounted.current = false; };
  }, [refresh]);

  const metric = label => data?.metrics?.find(item => item.label === label)?.count;
  return <>
    <div className="row report-universe-controls">
      <button type="button" disabled={busy} onClick={refresh}>{busy ? "Refreshing…" : "Refresh classification"}</button>
      <span className="muted" role="status">{message || (data?.generatedAt ? `Updated ${formatDate(data.generatedAt)}` : "No saved classification yet")}</span>
    </div>
    {data?.metrics?.length > 0 && <>
      <div className="report-cap-grid" aria-label="Market-cap counts">
        <article className="card report-cap-card cap-total"><span>Total listed equity</span><strong>{number(metric("Total unique listed equity companies"))}</strong></article>
        <article className="card report-cap-card cap-large"><span>Large cap</span><strong>{number(metric("Large-cap stocks"))}</strong></article>
        <article className="card report-cap-card cap-mid"><span>Mid cap</span><strong>{number(metric("Mid-cap stocks"))}</strong></article>
        <article className="card report-cap-card cap-small"><span>Small cap</span><strong>{number(metric("Small-cap stocks"))}</strong></article>
        <article className="card report-cap-card cap-pending"><span>New / pending classification</span><strong>{number(metric("New / pending AMFI classification"))}</strong></article>
      </div>
      <h3 className="report-subheading">Exchange coverage</h3>
      <div className="report-cap-grid" aria-label="Exchange coverage counts">
        <article className="card report-cap-card cap-total"><span>Listed on NSE</span><strong>{number(metric("Listed on NSE"))}</strong></article>
        <article className="card report-cap-card cap-total"><span>Listed on BSE</span><strong>{number(metric("Listed on BSE"))}</strong></article>
        <article className="card report-cap-card cap-mid"><span>Listed on both</span><strong>{number(metric("Listed on both NSE and BSE"))}</strong></article>
        <article className="card report-cap-card cap-small"><span>NSE only</span><strong>{number(metric("NSE-only equity companies"))}</strong></article>
        <article className="card report-cap-card cap-pending"><span>BSE only</span><strong>{number(metric("BSE-only equity companies"))}</strong></article>
      </div>
      <details className="report-source-details">
        <summary>Classification details</summary>
        <dl className="kv report-kv">
          <div><dt>AMFI classification period</dt><dd>{data.classificationPeriod ? `${formatDate(data.classificationPeriod.start)} to ${formatDate(data.classificationPeriod.end)}` : "Unavailable"}</dd></div>
          <div><dt>Last refreshed</dt><dd>{formatDate(data.generatedAt)}</dd></div>
          <div><dt>Exchange universe</dt><dd>NSE + BSE, deduplicated by ISIN</dd></div>
          <div><dt>Method</dt><dd>{data.note}</dd></div>
        </dl>
        <div className="row report-source-links">
          {Object.entries(data.sources || {}).map(([name, url]) => <a key={name} className="report-source-link" href={url} target="_blank" rel="noreferrer">{name.toUpperCase()} source</a>)}
        </div>
      </details>
    </>}
    {!data?.metrics?.length && !message && <p className="muted">No saved market-cap report yet. Refresh to download official exchange lists.</p>}
  </>;
}
