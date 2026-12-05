export function rankGapBands(days, year = "all") {
  const events = days
    .filter(day => year === "all" || day.date.startsWith(year + "-"))
    .flatMap(day => day.matches)
    .filter(match => match.main_open_gap_pct > 1 && match.main_open_gap_pct < 20);

  const ranges = [];
  for (let lower = 1; lower < 20; lower++) {
    for (let upper = lower + 1; upper <= 20; upper++) {
      let matches = 0, measured = 0, down = 0;
      for (const event of events) {
        if (event.main_open_gap_pct <= lower || event.main_open_gap_pct >= upper) continue;
        matches++;
        if (!Number.isFinite(event.next_open_pct) || !Number.isFinite(event.next_close_pct)) continue;
        measured++;
        if (event.next_close_pct < event.next_open_pct) down++;
      }
      ranges.push({ lower, upper, matches, measured, down, rate: measured ? down / measured : null });
    }
  }
  return ranges.sort((a, b) => (b.rate ?? -1) - (a.rate ?? -1)
    || b.measured - a.measured || a.lower - b.lower || a.upper - b.upper);
}
