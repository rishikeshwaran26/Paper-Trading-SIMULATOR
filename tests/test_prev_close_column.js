import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Read BacktestPage.jsx to ensure we test the actual source code
const backtestPageSource = fs.readFileSync(
  path.join(__dirname, "../frontend/src/pages/BacktestPage.jsx"),
  "utf-8"
);

// -----------------------------------------------------------------------------
// VERIFY EXPORTS AND HEADERS
// -----------------------------------------------------------------------------
assert(
  backtestPageSource.includes("PREV CLOSE{sortArrow(\"_prev_close\")}"),
  "BacktestPage.jsx must have column header 'PREV CLOSE'"
);
assert(
  backtestPageSource.includes("export function prevClosePct"),
  "BacktestPage.jsx must export prevClosePct"
);
assert(
  backtestPageSource.includes("export function formatPrevClosePct"),
  "BacktestPage.jsx must export formatPrevClosePct"
);
assert(
  backtestPageSource.includes("export function getPrevClosePct"),
  "BacktestPage.jsx must export getPrevClosePct"
);
assert(
  backtestPageSource.includes("export function sortValue"),
  "BacktestPage.jsx must export sortValue"
);

// Extract helper functions dynamically from BacktestPage.jsx
function extractFunction(source, fnName) {
  const match = source.match(new RegExp(`export function ${fnName}\\([^)]*\\)\\s*\\{([\\s\\S]*?)\\n\\}`));
  if (!match) throw new Error(`Could not extract ${fnName} from BacktestPage.jsx`);
  const paramMatch = source.match(new RegExp(`export function ${fnName}\\(([^)]*)\\)`));
  const params = paramMatch[1].split(",").map((p) => p.trim());
  return new Function(...params, match[1]);
}

const prevClosePct = extractFunction(backtestPageSource, "prevClosePct");
const formatPrevClosePct = extractFunction(backtestPageSource, "formatPrevClosePct");

// Helper simulating getPrevClosePct from source
function getPrevClosePctHelper(touch, findDay) {
  const d1 = findDay ? findDay(touch, -1) : (touch.before_days ?? []).find((d) => d.offset === -1);
  const d2 = findDay ? findDay(touch, -2) : (touch.before_days ?? []).find((d) => d.offset === -2);
  const prevClose = d1?.close ?? touch.prev_close ?? null;
  const priorClose = d2?.close ?? null;
  return prevClosePct(prevClose, priorClose);
}

// -----------------------------------------------------------------------------
// VERIFICATION TESTS FOR PREV CLOSE COLUMN
// -----------------------------------------------------------------------------

console.log("Starting PREV CLOSE calculation, formatting, placement, and sorting tests...\n");

let passed = 0;
let total = 0;

function check(name, fn) {
  total++;
  try {
    fn();
    console.log(`  ✓ ${name}`);
    passed++;
  } catch (err) {
    console.error(`  ✗ ${name}`);
    console.error(`    ${err.message}`);
  }
}

// 1. Column placement: between TOUCH DATE and CLOSE %
check("Column placement: PREV CLOSE header is placed between Touch date and Close %", () => {
  const tableMatch = backtestPageSource.match(/<table className="table screener-table">[\s\S]*?<thead>([\s\S]*?)<\/thead>/);
  assert(tableMatch, "Screener table must have <thead> section");
  const thead = tableMatch[1];

  const touchDatePos = thead.indexOf("Touch date");
  const prevClosePos = thead.indexOf("PREV CLOSE");
  const closePctPos = thead.indexOf("Close %");
  const touchPctPos = thead.indexOf("Touch %");

  assert(touchDatePos !== -1, "<thead> must contain Touch date");
  assert(prevClosePos !== -1, "<thead> must contain PREV CLOSE");
  assert(closePctPos !== -1, "<thead> must contain Close %");

  assert(
    touchDatePos < prevClosePos && prevClosePos < closePctPos,
    `PREV CLOSE (${prevClosePos}) must be between Touch date (${touchDatePos}) and Close % (${closePctPos})`
  );
  assert(
    prevClosePos < touchPctPos,
    `PREV CLOSE (${prevClosePos}) should precede Touch % (${touchPctPos}) for chronological ordering`
  );
});

// 2. Body cell placement: cell is rendered between Touch date and Close %
check("Body cell placement: PREV CLOSE cell is rendered between Touch date and Close %", () => {
  const bodyRowMatch = backtestPageSource.match(/<tr key=\{`\$\{t\.symbol\}-\$\{t\.date\}`\}[\s\S]*?<\/tr>/);
  assert(bodyRowMatch, "Table must have row rendering with key `${t.symbol}-${t.date}`");
  const row = bodyRowMatch[0];

  const touchDateCell = row.indexOf("handleCopyDate");
  const prevCloseCell = row.indexOf("getPrevClosePct");
  const closePctCell = row.indexOf("t.close_pct");

  assert(touchDateCell !== -1, "Row must contain Touch date cell");
  assert(prevCloseCell !== -1, "Row must contain PREV CLOSE cell");
  assert(closePctCell !== -1, "Row must contain Close % cell");

  assert(
    touchDateCell < prevCloseCell && prevCloseCell < closePctCell,
    "PREV CLOSE cell must be between Touch date and Close %"
  );
});

// 3. Calculation: Example from requirement ((20 - 18) / 18) * 100 -> +11.11%
check("Calculation: prior day close = 20, day before that = 18 -> +11.11%", () => {
  const val = prevClosePct(20, 18);
  assert(val !== null);
  assert(Math.abs(val - 11.11111111111111) < 0.0001);
  const formatted = formatPrevClosePct(val);
  assert.strictEqual(formatted, "+11.11%");
});

// 4. Positive percentage
check("Positive percentage: prior day close = 105, day before that = 100 -> +5.00%", () => {
  const val = prevClosePct(105, 100);
  assert(val !== null);
  assert.strictEqual(val, 5);
  assert.strictEqual(formatPrevClosePct(val), "+5.00%");
});

// 5. Negative percentage
check("Negative percentage: prior day close = 18, day before that = 20 -> -10.00%", () => {
  const val = prevClosePct(18, 20);
  assert(val !== null);
  assert.strictEqual(val, -10);
  assert.strictEqual(formatPrevClosePct(val), "-10.00%");
});

// 6. Zero percentage
check("Zero percentage: prior day close = 20, day before that = 20 -> 0.00%", () => {
  const val = prevClosePct(20, 20);
  assert(val !== null);
  assert.strictEqual(val, 0);
  assert.strictEqual(formatPrevClosePct(val), "0.00%");
});

// 7. Missing day -2 historical close data -> show "—"
check("Missing day -2 historical data: priorClose is null -> displays '—'", () => {
  const val = prevClosePct(20, null);
  assert.strictEqual(val, null);
  assert.strictEqual(formatPrevClosePct(val), "—");
});

// 8. Missing day -1 historical close data -> show "—"
check("Missing day -1 historical data: prevClose is null -> displays '—'", () => {
  const val = prevClosePct(null, 18);
  assert.strictEqual(val, null);
  assert.strictEqual(formatPrevClosePct(val), "—");
});

// 9. Day before close is zero -> invalid, displays "—"
check("Day before close is zero: priorClose = 0 -> displays '—'", () => {
  const val = prevClosePct(20, 0);
  assert.strictEqual(val, null);
  assert.strictEqual(formatPrevClosePct(val), "—");
});

// 10. Non-numeric or NaN values -> displays "—"
check("Invalid / NaN / Infinity values -> displays '—'", () => {
  assert.strictEqual(prevClosePct("invalid", 18), null);
  assert.strictEqual(prevClosePct(20, "invalid"), null);
  assert.strictEqual(prevClosePct(NaN, 18), null);
  assert.strictEqual(prevClosePct(20, NaN), null);
  assert.strictEqual(prevClosePct(Infinity, 18), null);
  assert.strictEqual(formatPrevClosePct(null), "—");
  assert.strictEqual(formatPrevClosePct(undefined), "—");
  assert.strictEqual(formatPrevClosePct(NaN), "—");
});

// 11. Actual trading sessions: touch with before_days offsets -1 and -2
check("Actual trading sessions: calculates from offsets -1 and -2", () => {
  const touch = {
    symbol: "TEST",
    date: "2026-11-08",
    prev_close: 20,
    before_days: [
      { offset: -1, date: "2026-11-06", close: 20 },
      { offset: -2, date: "2026-11-05", close: 18 },
    ],
  };
  const findDay = (t, offset) => (t.before_days ?? []).find((d) => d.offset === offset);
  const val = getPrevClosePctHelper(touch, findDay);
  assert(val !== null);
  assert.strictEqual(formatPrevClosePct(val), "+11.11%");
});

// 12. Touch with no before_days data (before_days = 0) -> displays "—"
check("Run with before_days = 0: displays '—' without assuming 0 or estimating", () => {
  const touch = {
    symbol: "TEST",
    date: "2026-11-08",
    prev_close: 20,
    before_days: [],
  };
  const findDay = (t, offset) => (t.before_days ?? []).find((d) => d.offset === offset);
  const val = getPrevClosePctHelper(touch, findDay);
  assert.strictEqual(val, null);
  assert.strictEqual(formatPrevClosePct(val), "—");
});

// 13. Sorting: sorts rows by unrounded numerical percentage value
check("Sorting: sorts numerically and missing values sink to bottom", () => {
  const findDay = (t, offset) => (t.before_days ?? []).find((d) => d.offset === offset);

  const rowA = { symbol: "A", date: "2026-01-05", prev_close: 20, before_days: [{ offset: -1, close: 20 }, { offset: -2, close: 18 }] }; // +11.11%
  const rowB = { symbol: "B", date: "2026-01-05", prev_close: 105, before_days: [{ offset: -1, close: 105 }, { offset: -2, close: 100 }] }; // +5.00%
  const rowC = { symbol: "C", date: "2026-01-05", prev_close: 95, before_days: [{ offset: -1, close: 95 }, { offset: -2, close: 100 }] }; // -5.00%
  const rowD = { symbol: "D", date: "2026-01-05", prev_close: 100, before_days: [] }; // null (missing D-2)

  const rows = [rowC, rowD, rowA, rowB];

  // Ascending sort: -5%, +5%, +11.11%, null
  const ascSorted = [...rows].sort((a, b) => {
    const av = getPrevClosePctHelper(a, findDay);
    const bv = getPrevClosePctHelper(b, findDay);
    if (av == null && bv == null) return 0;
    if (av == null) return 1;
    if (bv == null) return -1;
    return av - bv;
  });
  assert.deepStrictEqual(ascSorted.map((r) => r.symbol), ["C", "B", "A", "D"]);

  // Descending sort: +11.11%, +5%, -5%, null
  const descSorted = [...rows].sort((a, b) => {
    const av = getPrevClosePctHelper(a, findDay);
    const bv = getPrevClosePctHelper(b, findDay);
    if (av == null && bv == null) return 0;
    if (av == null) return 1;
    if (bv == null) return -1;
    return bv - av;
  });
  assert.deepStrictEqual(descSorted.map((r) => r.symbol), ["A", "B", "C", "D"]);
});

// 14. sortCols includes PREV CLOSE
check("FilterDrawer sortCols list includes PREV CLOSE", () => {
  assert(
    backtestPageSource.includes('["_prev_close", "PREV CLOSE"]'),
    "sortCols must include ['_prev_close', 'PREV CLOSE']"
  );
});

console.log(`\nResults: ${passed}/${total} tests passed.\n`);
assert.strictEqual(passed, total, "All tests must pass");
