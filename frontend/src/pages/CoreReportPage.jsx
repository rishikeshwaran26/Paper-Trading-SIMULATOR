import { api } from "../api.js";
import { ErrorBanner, Loading } from "../components/Status.jsx";
import { useApi } from "../useApi.js";

const dates = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "UTC" });
const formatDate = value => dates.format(new Date(value));
const signedPercent = new Intl.NumberFormat("en-IN", {
  style: "percent", signDisplay: "exceptZero", minimumFractionDigits: 2, maximumFractionDigits: 2,
});
const formatMove = value => value == null ? "—" : signedPercent.format(value / 100);
const declineRate = new Intl.NumberFormat("en-IN", { style: "percent", maximumFractionDigits: 2 });

export default function CoreReportPage() {
  const { data, loading, error, reload } = useApi(api.coreFirstAnalysis);
  const covered = data?.days.filter(day => day.available).length ?? 0;
  const matches = data?.days.flatMap(day => day.matches.map(match => ({ ...match, freezeDate: day.date }))) ?? [];
  const comparable = matches.filter(match => Number.isFinite(match.next_open_pct) && Number.isFinite(match.next_close_pct));
  const declined = comparable.filter(match => match.next_close_pct < match.next_open_pct).length;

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
      {matches.length > 0 && (
        <section className="card top-gainers-results" aria-labelledby="next-session-title">
          <div className="top-gainers-summary">
            <strong id="next-session-title">Next trading day by stock</strong>
            <span className="muted">
              Closed below open: {comparable.length
                ? <strong>{declined} of {comparable.length} ({declineRate.format(declined / comparable.length)})</strong>
                : "Unavailable"}
              {matches.length > comparable.length && ` · ${matches.length - comparable.length} missing open or close`}
            </span>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead><tr>
                <th scope="col">Symbol</th>
                <th scope="col">Freeze date</th>
                <th scope="col">Next trading date</th>
                <th scope="col" className="num">Open %</th>
                <th scope="col" className="num">Close %</th>
              </tr></thead>
              <tbody>{matches.map(match => (
                <tr key={`${match.freezeDate}-${match.symbol}`}>
                  <th scope="row">{match.symbol}</th>
                  <td>{formatDate(match.freezeDate)}</td>
                  <td>{formatDate(match.next_date)}</td>
                  <td className="num">{formatMove(match.next_open_pct)}</td>
                  <td className="num">{formatMove(match.next_close_pct)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <p className="muted top-gainers-footnote">
            Open and close each show the percentage change from the freeze-day close.
            A dash indicates unavailable next-session data.
          </p>
        </section>
      )}
    </section>
  );
}
