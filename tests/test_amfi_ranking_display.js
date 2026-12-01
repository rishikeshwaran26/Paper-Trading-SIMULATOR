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
// VERIFY EXPORTS AND FUNCTION DEFINITION
// -----------------------------------------------------------------------------
assert(
  backtestPageSource.includes("export function formatSymbolWithRank"),
  "BacktestPage.jsx must export formatSymbolWithRank"
);

// Extract helper function dynamically from BacktestPage.jsx
function extractFunction(source, fnName) {
  const match = source.match(new RegExp(`export function ${fnName}\\([^)]*\\)\\s*\\{([\\s\\S]*?)\\n\\}`));
  if (!match) throw new Error(`Could not extract ${fnName} from BacktestPage.jsx`);
  const paramMatch = source.match(new RegExp(`export function ${fnName}\\(([^)]*)\\)`));
  const params = paramMatch[1].split(",").map((p) => p.trim());
  return new Function(...params, match[1]);
}

const formatSymbolWithRank = extractFunction(backtestPageSource, "formatSymbolWithRank");

// -----------------------------------------------------------------------------
// VERIFICATION TESTS FOR AMFI RANKING DISPLAY & CLIPBOARD
// -----------------------------------------------------------------------------

console.log("Starting AMFI Market-Cap Ranking Display verification tests...\n");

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

// 1. Correct ranking for matched stocks
check("Correct ranking for matched stocks (Large, Mid, Small Cap)", () => {
  // Large Cap
  assert.strictEqual(formatSymbolWithRank("RELIANCE", 1), "RELIANCE (1)");
  assert.strictEqual(formatSymbolWithRank("TCS", 6), "TCS (6)");
  assert.strictEqual(formatSymbolWithRank("HDFCBANK", 2), "HDFCBANK (2)");
  assert.strictEqual(formatSymbolWithRank("INFY", 9), "INFY (9)");
  assert.strictEqual(formatSymbolWithRank("POLYCAB", 82), "POLYCAB (82)");

  // Mid Cap
  assert.strictEqual(formatSymbolWithRank("FEDERALBNK", 150), "FEDERALBNK (150)");
  assert.strictEqual(formatSymbolWithRank("DIXON", 159), "DIXON (159)");

  // Small Cap
  assert.strictEqual(formatSymbolWithRank("20MICRONS", 1746), "20MICRONS (1746)");
});

// 2. Unmatched stocks display (-)
check("Unmatched stocks display (-) in parentheses", () => {
  assert.strictEqual(formatSymbolWithRank("DELPHI", null), "DELPHI (-)");
  assert.strictEqual(formatSymbolWithRank("DELPHI", undefined), "DELPHI (-)");
  assert.strictEqual(formatSymbolWithRank("DELPHI", "-"), "DELPHI (-)");
  assert.strictEqual(formatSymbolWithRank("DELPHI", ""), "DELPHI (-)");
  assert.strictEqual(formatSymbolWithRank("XYZ_UNKNOWN", null), "XYZ_UNKNOWN (-)");
});

// 3. Parentheses always appear - never blank
check("Every stock must display parentheses, never left blank", () => {
  const testCases = [
    { sym: "RELIANCE", rank: 1, expected: "RELIANCE (1)" },
    { sym: "TCS", rank: 6, expected: "TCS (6)" },
    { sym: "DELPHI", rank: null, expected: "DELPHI (-)" },
    { sym: "TEST", rank: undefined, expected: "TEST (-)" },
    { sym: "FOO", rank: "-", expected: "FOO (-)" },
    { sym: "BAR", rank: "", expected: "BAR (-)" },
    { sym: "BAZ", rank: NaN, expected: "BAZ (-)" },
  ];

  for (const tc of testCases) {
    const formatted = formatSymbolWithRank(tc.sym, tc.rank);
    assert.strictEqual(formatted, tc.expected);
    assert(formatted.includes("("), `Must contain opening parenthesis: ${formatted}`);
    assert(formatted.endsWith(")"), `Must end with closing parenthesis: ${formatted}`);
    assert(!formatted.includes("()"), `Must not leave rank empty inside parentheses: ${formatted}`);
  }
});

// 4. Large Cap, Mid Cap, and Small Cap are supported
check("Supports Large Cap (1-100), Mid Cap (101-250), and Small Cap (251+) ranks", () => {
  assert.strictEqual(formatSymbolWithRank("RELIANCE", 1), "RELIANCE (1)");
  assert.strictEqual(formatSymbolWithRank("MID_STOCK", 101), "MID_STOCK (101)");
  assert.strictEqual(formatSymbolWithRank("MID_STOCK_2", 250), "MID_STOCK_2 (250)");
  assert.strictEqual(formatSymbolWithRank("SMALL_STOCK", 251), "SMALL_STOCK (251)");
  assert.strictEqual(formatSymbolWithRank("MICRO_STOCK", 5000), "MICRO_STOCK (5000)");
});

// 5. String-numeric ranks supported
check("Handles string ranks gracefully e.g. '1', '150'", () => {
  assert.strictEqual(formatSymbolWithRank("RELIANCE", "1"), "RELIANCE (1)");
  assert.strictEqual(formatSymbolWithRank("FEDERALBNK", "150"), "FEDERALBNK (150)");
});

// 6. Empty symbol edge case
check("Returns empty string for null or empty symbol", () => {
  assert.strictEqual(formatSymbolWithRank("", 1), "");
  assert.strictEqual(formatSymbolWithRank(null, 1), "");
  assert.strictEqual(formatSymbolWithRank(undefined, 1), "");
});

// 7. Clipboard functionality: clicking symbol copies ONLY the original symbol
check("Clicking symbol copies only original NSE symbol without ranking or parentheses", () => {
  // In BacktestPage.jsx, the click handler must pass t.symbol to handleCopySymbol
  assert(
    backtestPageSource.includes("onClick={(e) => handleCopySymbol(t.symbol, e)}"),
    "handleCopySymbol must receive only t.symbol"
  );
  assert(
    !backtestPageSource.includes("handleCopySymbol(formatSymbolWithRank"),
    "handleCopySymbol must NEVER receive formatSymbolWithRank output"
  );
  assert(
    !backtestPageSource.includes("copyToClipboard(`${t.symbol} ("),
    "Clipboard must NEVER contain parentheses or rank"
  );
});

// 8. Symbol cell markup renders formatSymbolWithRank
check("Symbol cell renders formatSymbolWithRank inside strong tag", () => {
  assert(
    backtestPageSource.includes("formatSymbolWithRank(t.symbol, t.amfi_rank)"),
    "BacktestPage.jsx must call formatSymbolWithRank with t.symbol"
  );
});

// 9. Sorting behaviour remains based on t.symbol
check("Sorting behaviour on symbol column remains based on t.symbol", () => {
  assert(
    backtestPageSource.includes('if (key === "symbol") return t.symbol;'),
    "sortValue for symbol must return unmodified t.symbol"
  );
});

console.log(`\nResults: ${passed}/${total} tests passed.\n`);
assert.strictEqual(passed, total, "All tests must pass");
