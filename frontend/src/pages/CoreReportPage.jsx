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
const januaryWeeks = [[1, 7], [8, 14], [15, 21], [22, 31]];

export default function CoreReportPage() {
  const { data, loading, error, reload } = useApi(api.coreFirstAnalysis);

  return (
    <section aria-labelledby="first-analysis">
      <h2 id="first-analysis">1st analysis</h2>
      <p className="muted">20% upper-circuit candidates · 1–31 January 2025 · NSE EQ</p>
      {loading && <Loading label="Reading January trading sessions…" />}
      <ErrorBanner error={error} onRetry={reload} />
      {data && <>
        <details className="core-report-group" open>
          <summary>Weekly Analysis</summary>
          <div className="core-report-children">
            <details className="core-report-group" open>
              <summary>2025</summary>
              <div className="core-report-children">
                <details className="core-report-group" open>
                  <summary>January <span className="muted">4 weekly reports</span></summary>
                  <div className="core-report-children">
                    {januaryWeeks.map(([start, end], index) => (
                      <WeekReport key={start} week={index + 1} start={start} end={end}
                        days={data.days.filter(({ date }) => {
                          const day = Number(date.slice(-2));
                          return day >= start && day <= end;
                        })} />
                    ))}
                  </div>
                </details>
              </div>
            </details>
          </div>
        </details>
        <p className="muted">
          The daily high and close must both be within {data.tolerance} percentage points of +{data.target_pct}%,
          and the close must be within that same tolerance of the high. Cached bhavcopy prices identify
          candidates at the close. Official circuit status and lock duration require separate data.
        </p>
      </>}
    </section>
  );
}

function WeekReport({ week, start, end, days }) {
  const covered = days.filter(day => day.available).length;
  const matches = days.flatMap(day => day.matches.map(match => ({ ...match, freezeDate: day.date })));
  const unique = new Set(matches.map(match => match.symbol)).size;
  const comparable = matches.filter(match => Number.isFinite(match.next_open_pct) && Number.isFinite(match.next_close_pct));
  const declined = comparable.filter(match => match.next_close_pct < match.next_open_pct).length;
  const heading = `january-week-${week}`;
  const nextHeading = `${heading}-next-session`;

  return (
    <details className="core-report-group core-report-week">
      <summary id={heading}>
        <span>Week {week} Analysis</span>
        <span className="muted">{start}–{end} Jan 2025</span>
        <span className="core-report-count">{covered > 0 ? `${matches.length} matches` : "Data unavailable"}</span>
      </summary>
      <div className="core-report-children">
        <div className="card top-gainers-results">
          <div className="top-gainers-summary">
            {covered > 0 && <strong>{unique} unique symbols · {matches.length} stock-day matches</strong>}
            <span className="muted">{covered} of {days.length} sessions with usable data</span>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th scope="col">Session</th><th scope="col">Count</th><th scope="col">Matching symbols</th></tr></thead>
              <tbody>{days.map(day => (
                <tr key={day.date}>
                  <th scope="row">{formatDate(day.date)}</th>
                  <td>{day.count ?? "—"}</td>
                  <td>{!day.available ? "Data unavailable" :
                    day.matches.length ? day.matches.map(match => match.symbol).join(", ") : "None"}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </div>
      {matches.length > 0 && (
        <section className="card top-gainers-results" aria-labelledby={nextHeading}>
          <div className="top-gainers-summary">
            <strong id={nextHeading}>Next trading day by stock</strong>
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
      </div>
    </details>
  );
}
