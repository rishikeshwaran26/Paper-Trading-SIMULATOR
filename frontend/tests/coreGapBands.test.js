import assert from "node:assert/strict";
import test from "node:test";
import { rankGapBands } from "../src/coreGapBands.js";

test("compares all overlapping whole-percent ranges with strict endpoints", () => {
  const event = (gap, close) => ({
    main_open_gap_pct: gap, next_open_pct: gap, next_close_pct: close,
  });
  const days = [
    { date: "2025-12-31", matches: [
      event(1, 0), event(1.01, 1), event(5, 5), event(5.5, 4), event(6, null),
    ] },
    { date: "2026-01-02", matches: [event(19.99, 20), event(20, 0), event(null, null)] },
  ];
  const rows = rankGapBands(days);
  const counts = (lower, upper) => {
    const { matches, measured, down } = rows.find(row => row.lower === lower && row.upper === upper);
    return [matches, measured, down];
  };
  assert.equal(new Set(rows.map(row => row.lower + "-" + row.upper)).size, 190);
  assert.deepEqual(counts(1, 20), [5, 4, 2]);
  assert.deepEqual(counts(5, 6), [1, 1, 1]);
  assert.deepEqual(counts(4, 7), [3, 2, 1]);
  assert.deepEqual(counts(19, 20), [1, 1, 0]);
  assert.deepEqual(rows[0], { lower: 1, upper: 2, matches: 1, measured: 1, down: 1, rate: 1 });
  assert.equal(rows.at(-1).rate, null);
  assert.equal(rankGapBands(days, "2026").find(row => row.upper === 20 && row.lower === 1).measured, 1);
});
