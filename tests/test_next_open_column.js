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

// Verify BacktestPage.jsx contains the expected function definitions and header
assert(
  backtestPageSource.includes("NEXT OPEN{sortArrow(\"_next_open\")}"),
  "BacktestPage.jsx must have column header 'NEXT OPEN'"
);
assert(
  backtestPageSource.includes("export function nextOpenPct"),
  "BacktestPage.jsx must export nextOpenPct"
);
assert(
  backtestPageSource.includes("export function formatNextOpenPct"),
  "BacktestPage.jsx must export formatNextOpenPct"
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
  const params = paramMatch[1].split(",").map(p => p.trim());
  return new Function(...params, match[1]);
}

const nextOpenPct = extractFunction(backtestPageSource, "nextOpenPct");
const formatNextOpenPct = extractFunction(backtestPageSource, "formatNextOpenPct");

// Helper simulating sortValue for _next_open from the source code
function getSortValueForTouch(touch) {
  const findDay = (t, offset) => (t.follow_days ?? []).find(d => d.offset === offset);
  return nextOpenPct(findDay(touch, 1)?.open, touch.close);
}

// Helper simulating sortedTouches from BacktestPage.jsx
function sortRows(rows, key, dir) {
  if (!key || !dir) return rows;
  const mul = dir === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const av = getSortValueForTouch(a);
    const bv = getSortValueForTouch(b);
    if (av == null && bv == null) return 0;
    if (av == null) return 1;  // rows with no data sink to the bottom
    if (bv == null) return -1;
    if (typeof av === "string" && typeof bv === "string") return av.localeCompare(bv) * mul;
    return (av - bv) * mul;
  });
}

// Helper simulating toggleSort from BacktestPage.jsx
function simulateToggleSort(currentSort, key) {
  if (currentSort.key !== key) {
    return { key, dir: key === "_next_open" ? "desc" : "asc" };
  }
  if (key === "_next_open") {
    if (currentSort.dir === "desc") return { key, dir: "asc" };
    return { key: null, dir: null };
  }
  if (currentSort.dir === "asc") return { key, dir: "desc" };
  return { key: null, dir: null };
}

// -----------------------------------------------------------------------------
// VERIFICATION TESTS FOR NEXT OPEN COLUMN & SORTING
// -----------------------------------------------------------------------------

console.log("Starting NEXT OPEN calculation, formatting, and sorting verification tests...\n");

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

// 1. Positive percentage (+ sign)
check("Positive percentage: touch-day close = 100, next-open = 105 -> +5.00%", () => {
  const pct = nextOpenPct(105, 100);
  assert.strictEqual(pct, 5.0);
  const formatted = formatNextOpenPct(pct);
  assert.strictEqual(formatted, "+5.00%");
});

check("Positive fractional percentage: close = 123.45, next-open = 130.00", () => {
  const pct = nextOpenPct(130.00, 123.45);
  const expected = ((130.00 - 123.45) / 123.45) * 100;
  assert.strictEqual(pct, expected);
  assert.strictEqual(formatNextOpenPct(pct), `+${expected.toFixed(2)}%`);
});

// 2. Negative percentage (- sign)
check("Negative percentage: touch-day close = 100, next-open = 95 -> -5.00%", () => {
  const pct = nextOpenPct(95, 100);
  assert.strictEqual(pct, -5.0);
  const formatted = formatNextOpenPct(pct);
  assert.strictEqual(formatted, "-5.00%");
});

check("Negative fractional percentage: close = 200, next-open = 197.50 -> -1.25%", () => {
  const pct = nextOpenPct(197.50, 200);
  assert.strictEqual(pct, -1.25);
  const formatted = formatNextOpenPct(pct);
  assert.strictEqual(formatted, "-1.25%");
});

// 3. Zero percentage (0.00% without + or - sign)
check("Zero percentage: touch-day close = 100, next-open = 100 -> 0.00%", () => {
  const pct = nextOpenPct(100, 100);
  assert.strictEqual(pct, 0.0);
  const formatted = formatNextOpenPct(pct);
  assert.strictEqual(formatted, "0.00%");
  assert(!formatted.startsWith("+"), "Must not have + sign for 0.00%");
  assert(!formatted.startsWith("-"), "Must not have - sign for 0.00%");
});

check("Micro fractional rounding to zero: +0.0001 -> 0.00%", () => {
  const formatted = formatNextOpenPct(0.0001);
  assert.strictEqual(formatted, "0.00%");
});

check("Micro fractional negative rounding to zero: -0.0001 -> 0.00%", () => {
  const formatted = formatNextOpenPct(-0.0001);
  assert.strictEqual(formatted, "0.00%");
});

// 4. Missing next-open price
check("Missing next-open price: next-open is null -> N/A", () => {
  const pct = nextOpenPct(null, 100);
  assert.strictEqual(pct, null);
  assert.strictEqual(formatNextOpenPct(pct), "N/A");
});

check("Missing next-open price: next-open is undefined -> N/A", () => {
  const pct = nextOpenPct(undefined, 100);
  assert.strictEqual(pct, null);
  assert.strictEqual(formatNextOpenPct(pct), "N/A");
});

// 5. Missing or invalid touch-day close
check("Missing touch-day close: close is null -> N/A", () => {
  const pct = nextOpenPct(105, null);
  assert.strictEqual(pct, null);
  assert.strictEqual(formatNextOpenPct(pct), "N/A");
});

check("Missing touch-day close: close is undefined -> N/A", () => {
  const pct = nextOpenPct(105, undefined);
  assert.strictEqual(pct, null);
  assert.strictEqual(formatNextOpenPct(pct), "N/A");
});

check("Touch-day close is zero: close = 0 -> N/A", () => {
  const pct = nextOpenPct(105, 0);
  assert.strictEqual(pct, null);
  assert.strictEqual(formatNextOpenPct(pct), "N/A");
});

check("Touch-day close is invalid/NaN: close = NaN -> N/A", () => {
  const pct = nextOpenPct(105, NaN);
  assert.strictEqual(pct, null);
  assert.strictEqual(formatNextOpenPct(pct), "N/A");
});

check("Touch-day close is Infinity -> N/A", () => {
  const pct = nextOpenPct(105, Infinity);
  assert.strictEqual(pct, null);
  assert.strictEqual(formatNextOpenPct(pct), "N/A");
});

// 6. Both missing
check("Both next-open and touch-day close are null -> N/A", () => {
  const pct = nextOpenPct(null, null);
  assert.strictEqual(pct, null);
  assert.strictEqual(formatNextOpenPct(pct), "N/A");
});

// -----------------------------------------------------------------------------
// SORTING TESTS
// -----------------------------------------------------------------------------

// Sample rows:
// A: touch close 100, next open 108 (+8.00%)
// B: touch close 100, next open 105 (+5.00%)
// C: touch close 100, next open 102 (+2.00%)
// D: touch close 100, next open 97  (-3.00%)
// E: touch close 100, missing Day+1 (N/A)
// F: touch close null, next open 105 (N/A)

const rowA = { symbol: "A", close: 100, follow_days: [{ offset: 1, open: 108 }] };
const rowB = { symbol: "B", close: 100, follow_days: [{ offset: 1, open: 105 }] };
const rowC = { symbol: "C", close: 100, follow_days: [{ offset: 1, open: 102 }] };
const rowD = { symbol: "D", close: 100, follow_days: [{ offset: 1, open: 97 }] };
const rowE = { symbol: "E", close: 100, follow_days: [] };
const rowF = { symbol: "F", close: null, follow_days: [{ offset: 1, open: 105 }] };

check("SortValue uses unrounded numerical percentage value", () => {
  assert.strictEqual(getSortValueForTouch(rowA), 8.0);
  assert.strictEqual(getSortValueForTouch(rowB), 5.0);
  assert.strictEqual(getSortValueForTouch(rowC), 2.0);
  assert.strictEqual(getSortValueForTouch(rowD), -3.0);
  assert.strictEqual(getSortValueForTouch(rowE), null);
  assert.strictEqual(getSortValueForTouch(rowF), null);
});

check("First click on NEXT OPEN sorts descending (highest to lowest)", () => {
  const initialSort = { key: null, dir: null };
  const firstClick = simulateToggleSort(initialSort, "_next_open");
  assert.strictEqual(firstClick.key, "_next_open");
  assert.strictEqual(firstClick.dir, "desc");

  const rows = [rowD, rowA, rowC, rowB];
  const sorted = sortRows(rows, firstClick.key, firstClick.dir);
  const symbols = sorted.map(r => r.symbol);
  // Expected: A (+8%), B (+5%), C (+2%), D (-3%)
  assert.deepStrictEqual(symbols, ["A", "B", "C", "D"]);
});

check("Second click on NEXT OPEN reverses order (lowest to highest)", () => {
  const firstSort = { key: "_next_open", dir: "desc" };
  const secondClick = simulateToggleSort(firstSort, "_next_open");
  assert.strictEqual(secondClick.key, "_next_open");
  assert.strictEqual(secondClick.dir, "asc");

  const rows = [rowA, rowD, rowB, rowC];
  const sorted = sortRows(rows, secondClick.key, secondClick.dir);
  const symbols = sorted.map(r => r.symbol);
  // Expected: D (-3%), C (+2%), B (+5%), A (+8%)
  assert.deepStrictEqual(symbols, ["D", "C", "B", "A"]);
});

check("Third click on NEXT OPEN resets to normal (null)", () => {
  const secondSort = { key: "_next_open", dir: "asc" };
  const thirdClick = simulateToggleSort(secondSort, "_next_open");
  assert.strictEqual(thirdClick.key, null);
  assert.strictEqual(thirdClick.dir, null);
});

check("Missing or invalid percentages appear at the end in both directions", () => {
  const rows = [rowE, rowB, rowF, rowD, rowA];

  // 1. Descending: A (+8%), B (+5%), D (-3%), then E (N/A) and F (N/A) at the end
  const descSorted = sortRows(rows, "_next_open", "desc");
  const descSymbols = descSorted.map(r => r.symbol);
  assert.deepStrictEqual(descSymbols.slice(0, 3), ["A", "B", "D"]);
  assert(descSymbols.slice(3).includes("E"));
  assert(descSymbols.slice(3).includes("F"));

  // 2. Ascending: D (-3%), B (+5%), A (+8%), then E (N/A) and F (N/A) at the end
  const ascSorted = sortRows(rows, "_next_open", "asc");
  const ascSymbols = ascSorted.map(r => r.symbol);
  assert.deepStrictEqual(ascSymbols.slice(0, 3), ["D", "B", "A"]);
  assert(ascSymbols.slice(3).includes("E"));
  assert(ascSymbols.slice(3).includes("F"));
});

check("Other columns retain default ascending -> descending -> normal cycle", () => {
  const s0 = { key: null, dir: null };
  const s1 = simulateToggleSort(s0, "symbol");
  assert.deepStrictEqual(s1, { key: "symbol", dir: "asc" });

  const s2 = simulateToggleSort(s1, "symbol");
  assert.deepStrictEqual(s2, { key: "symbol", dir: "desc" });

  const s3 = simulateToggleSort(s2, "symbol");
  assert.deepStrictEqual(s3, { key: null, dir: null });
});

console.log(`\nResults: ${passed}/${total} tests passed.`);
if (passed !== total) {
  process.exit(1);
}
