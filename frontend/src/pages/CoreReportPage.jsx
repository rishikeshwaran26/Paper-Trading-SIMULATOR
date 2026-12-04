import { api } from "../api.js";
import { ErrorBanner, Loading } from "../components/Status.jsx";
import { useApi } from "../useApi.js";

const dates = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "UTC" });
const formatDate = value => dates.format(new Date(value));

export default function CoreReportPage() {
  const { data, loading, error, reload } = useApi(api.coreFirstAnalysis);
  const covered = data?.days.filter(day => day.available).length ?? 0;

  return (
    <section aria-labelledby="first-analysis">
      <h2 id="first-analysis">1st analysis</h2>
      <p className="muted">20% upper-circuit candidates · 1–7 January 2025 · NSE EQ</p>
      {loading && <Loading label="Reading January trading sessions…" />}
      <ErrorBanner error={error} onRetry={reload} />
      {data && (
        <div className="card top-gainers-results">
          <div className="top-gainers-summary">
            {covered > 0 && <strong>{data.unique_count} unique symbols · {data.total_count} stock-day matches</strong>}
            <span className="muted">{covered} of {data.days.length} sessions with usable data</span>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th scope="col">Session</th><th scope="col">Count</th><th scope="col">Matching symbols</th></tr></thead>
              <tbody>{data.days.map(day => (
                <tr key={day.date}>
                  <th scope="row">{formatDate(day.date)}</th>
                  <td>{day.count ?? "—"}</td>
                  <td>{!day.available ? "Data unavailable" :
                    day.matches.length ? day.matches.map(match => match.symbol).join(", ") : "None"}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <p className="muted top-gainers-footnote">
            The daily high and close must both be within {data.tolerance} percentage points of +{data.target_pct}%,
            and the close must be within that same tolerance of the high. Cached bhavcopy prices identify
            candidates at the close. Official circuit status and lock duration require separate data.
          </p>
        </div>
      )}
    </section>
  );
}
