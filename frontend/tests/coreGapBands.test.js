import assert from "node:assert/strict";
import test from "node:test";
import { rankGapBands } from "../src/coreGapBands.js";

test("ranks disjoint bands by close-below-open frequency using only comparable pairs", () => {
  const match = (upper, close) => ({
    main_gap_band: upper, next_open_pct: 7, next_close_pct: close, next_low_pct: -1,
  });
  const days = [
    { date: "2025-12-31", matches: [
      match(6, 6), match(6, 7), match(6, null), match(7, 8), match(8, 6), match(null, 5),
    ] },
    { date: "2026-01-02", matches: [match(9, 6), match(9, 5)] },
  ];
  const rows = rankGapBands(days);
  assert.deepEqual(rows.map(row => row.upper), [9, 8, 6, 7, 10]);
  assert.deepEqual(rows[2], { upper: 6, matches: 3, measured: 2, down: 1, rate: 0.5 });
  assert.equal(rows[3].rate, 0);
  assert.equal(rows[4].rate, null);
  assert.equal(rankGapBands(days, "2025")[0].upper, 8);
  assert.equal(rankGapBands(days, "2026")[0].measured, 2);
});
