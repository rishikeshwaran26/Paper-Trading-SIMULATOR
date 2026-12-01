import { useApi } from "../useApi.js";
import { api } from "../api.js";
import { ErrorBanner, Loading } from "../components/Status.jsx";
import { useState } from "react";
import AssetUniverse from "../components/AssetUniverse.jsx";
import MarketCapClassification from "../components/MarketCapClassification.jsx";

function formatDate(value) {
  if (!value) return "No data";
  return new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function SourceDetails({ source }) {
  return (
    <details className="report-source-details">
      <summary>Show coverage details</summary>
      <dl className="kv report-kv">
        <div><dt>First available session</dt><dd>{formatDate(source.start)}</dd></div>
        <div><dt>Latest available session</dt><dd>{formatDate(source.latest)}</dd></div>
        <div><dt>Trading sessions</dt><dd>{source.sessions.toLocaleString("en-IN")}</dd></div>
        {source.instruments != null && <div><dt>Instruments with data</dt><dd>{source.instruments.toLocaleString("en-IN")}</dd></div>}
        {source.stocks_latest != null && <div><dt>EQ symbols on latest session</dt><dd>{source.stocks_latest.toLocaleString("en-IN")}</dd></div>}
        {source.instruments_latest != null && <div><dt>Total symbols on latest session</dt><dd>{source.instruments_latest.toLocaleString("en-IN")}</dd></div>}
        {source.stocks != null && <div><dt>EQ symbols with minute data</dt><dd>{source.stocks.toLocaleString("en-IN")}</dd></div>}
        <div><dt>Source</dt><dd>{source.source}</dd></div>
      </dl>
    </details>
  );
}

function ReportSection({ title, description, openByDefault = false, children }) {
  const [open, setOpen] = useState(openByDefault);
  return (
    <section className={`report-section ${open ? "open" : ""}`}>
      <button
        className="report-section-toggle"
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="report-section-icon" aria-hidden="true">{open ? "−" : "+"}</span>
        <span className="report-section-copy">
          <strong>{title}</strong>
          <span>{description}</span>
        </span>
      </button>
      {open && <div className="report-section-content">{children}</div>}
    </section>
  );
}

export default function ReportPage() {
  const { data, loading, error, reload } = useApi(() => api.reportCoverage(), []);
  return (
    <div className="page">
      <h1>Report</h1>
      <p className="muted">Current coverage of the datasets available to Paper Trading.</p>
      {loading && <Loading label="Reading dataset coverage…" />}
      <ErrorBanner error={error} onRetry={reload} />
      {data && (
        <>
          <div className="report-sections">
            <ReportSection
              title="Historical Data"
              description={`${formatDate(data.start)} to ${formatDate(data.latest)} · checked ${formatDate(data.as_of)}`}
              openByDefault
            >
              <section className="card report-coverage-card">
                <div className="card-title">Dataset coverage</div>
                <div className="report-range">
                  <div><span className="muted">Overall start</span><strong>{formatDate(data.start)}</strong></div>
                  <div><span className="muted">Latest available</span><strong>{formatDate(data.latest)}</strong></div>
                  <div><span className="muted">Checked</span><strong>{formatDate(data.as_of)}</strong></div>
                </div>
                <p className="muted report-note">The latest date changes when a newer session is downloaded and validated.</p>
              </section>
              <section className="report-sources">
                {data.sources.map((source) => (
                  <article className="card report-source" key={source.id}>
                    <div className="report-source-heading">
                      <div><h2>{source.label}</h2><span className={`report-status ${source.status}`}>{source.status}</span></div>
                      <strong>{formatDate(source.latest)}</strong>
                    </div>
                    <p className="muted">{source.start ? `${formatDate(source.start)} to ${formatDate(source.latest)}` : "No sessions available"}</p>
                    <SourceDetails source={source} />
                  </article>
                ))}
              </section>
            </ReportSection>
          </div>
        </>
      )}
      <div className="report-sections" style={{marginTop: 14}}>
        <ReportSection title="Asset Universe" description="Exchange listings, fund codes, derivatives and sectors">
          <AssetUniverse />
        </ReportSection>
        <ReportSection title="Market-Cap Classification" description="Current equity universe and official AMFI cap buckets">
          <MarketCapClassification />
        </ReportSection>
      </div>
    </div>
  );
}
