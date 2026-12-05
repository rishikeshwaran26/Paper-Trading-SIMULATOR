export function rankGapBands(days, year = "all") {
  const bands = [6, 7, 8, 9, 10].map(upper => ({
    upper, matches: 0, measured: 0, down: 0, rate: null,
  }));
  for (const day of days) {
    if (year !== "all" && !day.date.startsWith(year + "-")) continue;
    for (const match of day.matches) {
      const upper = match.main_gap_band;
      if (!Number.isInteger(upper) || upper < 6 || upper > 10) continue;
      const band = bands[upper - 6];
      band.matches++;
      if (!Number.isFinite(match.next_open_pct) || !Number.isFinite(match.next_close_pct)) continue;
      band.measured++;
      if (match.next_close_pct < match.next_open_pct) band.down++;
    }
  }
  for (const band of bands) {
    if (band.measured) band.rate = band.down / band.measured;
  }
  return bands.sort((a, b) => (b.rate ?? -1) - (a.rate ?? -1)
    || b.measured - a.measured || a.upper - b.upper);
}
