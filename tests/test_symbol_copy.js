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

// Read styles.css to ensure hover and cursor styles are defined
const stylesSource = fs.readFileSync(
  path.join(__dirname, "../frontend/src/styles.css"),
  "utf-8"
);

console.log("Starting Click-to-Copy verification tests (Symbol & Touch Date)...\n");

let passed = 0;
let total = 0;

function check(name, fn) {
  total++;
  try {
    const res = fn();
    if (res instanceof Promise) {
      return res.then(() => {
        console.log(`  ✓ ${name}`);
        passed++;
      }).catch((err) => {
        console.error(`  ✗ ${name}`);
        console.error(`    ${err.message}`);
      });
    }
    console.log(`  ✓ ${name}`);
    passed++;
  } catch (err) {
    console.error(`  ✗ ${name}`);
    console.error(`    ${err.message}`);
  }
}

// 1. Verify CSS rules for cursor and hover effect for both symbol and date
check("CSS defines .symbol-copy and .date-copy with pointer cursor and hover effect", () => {
  assert(stylesSource.includes(".symbol-copy"), "styles.css must define .symbol-copy");
  assert(stylesSource.includes(".date-copy"), "styles.css must define .date-copy");
  assert(stylesSource.includes("cursor: pointer;"), "Must have cursor: pointer");
  assert(stylesSource.includes(".symbol-copy:hover"), "styles.css must define .symbol-copy:hover");
  assert(stylesSource.includes(".date-copy:hover"), "styles.css must define .date-copy:hover");
  assert(stylesSource.includes(".copied-badge"), "styles.css must define .copied-badge");
  assert(stylesSource.includes(".copy-error-badge"), "styles.css must define .copy-error-badge");
});

// 2. Verify BacktestPage.jsx symbol markup
check("Symbol markup in BacktestPage.jsx uses clickable element wrapping only t.symbol", () => {
  assert(backtestPageSource.includes("className=\"symbol-copy\""), "Must use symbol-copy class");
  assert(backtestPageSource.includes("handleCopySymbol(t.symbol"), "Must pass only t.symbol to handleCopySymbol");
  assert(!backtestPageSource.includes("handleCopySymbol(t.name"), "Must not pass company name");
  assert(backtestPageSource.includes("role=\"button\""), "Must have role='button' for accessibility");
  assert(backtestPageSource.includes("tabIndex={0}"), "Must have tabIndex={0}");
});

// 3. Verify BacktestPage.jsx touch date markup
check("Touch date markup in BacktestPage.jsx uses clickable element wrapping only t.date (not weekday)", () => {
  assert(backtestPageSource.includes("className=\"date-copy\""), "Must use date-copy class");
  assert(backtestPageSource.includes("handleCopyDate(t.date"), "Must pass only t.date (YYYY-MM-DD) to handleCopyDate");
  // Check that dayName is OUTSIDE date-copy
  const match = backtestPageSource.match(/<span\s+className="date-copy"[^>]*>([\s\S]*?)<\/span>/);
  assert(match, "Must find date-copy span");
  assert(match[1].includes("{t.date}"), "date-copy must wrap {t.date}");
  assert(!match[1].includes("dayName"), "date-copy must NOT include dayName or weekday");
});

// 4. Verify event propagation prevention
check("handleCopySymbol and handleCopyDate stop propagation and prevent default", () => {
  assert(backtestPageSource.includes("handleCopySymbol"), "Must have handleCopySymbol");
  assert(backtestPageSource.includes("handleCopyDate"), "Must have handleCopyDate");
  assert(backtestPageSource.includes("e.preventDefault()"), "Must call e.preventDefault()");
  assert(backtestPageSource.includes("e.stopPropagation()"), "Must call e.stopPropagation()");
});

// 5. Verify visual feedback rendered in JSX for date and symbol
check("JSX renders 'Copied!' feedback and error message for both symbol and date", () => {
  assert(backtestPageSource.includes("copiedSymbol === t.symbol"), "JSX must show feedback for symbol");
  assert(backtestPageSource.includes("copiedDateKey === `${t.symbol}|${t.date}`"), "JSX must show feedback for date");
  assert(backtestPageSource.includes("Copied!"), "JSX must render 'Copied!'");
  assert(backtestPageSource.includes("copyError"), "JSX must handle copyError");
  assert(backtestPageSource.includes("copyDateError"), "JSX must handle copyDateError");
});

// 6. Test copyToClipboard logic
const AsyncFunction = Object.getPrototypeOf(async function(){}).constructor;

function extractFunction(source, fnName) {
  const match = source.match(new RegExp(`export async function ${fnName}\\([^)]*\\)\\s*\\{([\\s\\S]*?)\\n\\}`));
  if (!match) throw new Error(`Could not extract ${fnName} from BacktestPage.jsx`);
  const paramMatch = source.match(new RegExp(`export async function ${fnName}\\(([^)]*)\\)`));
  const params = paramMatch[1].split(",").map(p => p.trim());
  return new AsyncFunction(...params, match[1]);
}

const copyToClipboard = extractFunction(backtestPageSource, "copyToClipboard");

function mockNavigator(clipboard) {
  Object.defineProperty(globalThis, "navigator", {
    value: clipboard !== undefined ? { clipboard } : {},
    configurable: true,
    writable: true,
  });
}

async function runAsyncTests() {
  // Test successful symbol copy
  await check("copyToClipboard copies exact symbol (e.g. DPWIRES)", async () => {
    let written = null;
    mockNavigator({
      writeText: async (text) => {
        written = text;
      }
    });
    const result = await copyToClipboard("DPWIRES");
    assert.strictEqual(written, "DPWIRES");
    assert.strictEqual(result, "DPWIRES");
  });

  // Test successful date copy
  await check("copyToClipboard copies exact date in YYYY-MM-DD format (e.g. 2026-10-05)", async () => {
    let written = null;
    mockNavigator({
      writeText: async (text) => {
        written = text;
      }
    });
    const result = await copyToClipboard("2026-10-05");
    assert.strictEqual(written, "2026-10-05");
    assert.strictEqual(result, "2026-10-05");
    assert(!written.includes("("), "Must not include parentheses");
    assert(!written.includes("Mon"), "Must not include weekday");
  });

  // Test failure when navigator.clipboard is missing
  await check("copyToClipboard throws clear error when Clipboard API unavailable", async () => {
    mockNavigator(undefined);
    let errorCaught = null;
    try {
      await copyToClipboard("2026-10-05");
    } catch (err) {
      errorCaught = err;
    }
    assert(errorCaught !== null, "Should have thrown an error");
    assert(errorCaught.message.includes("Clipboard API unavailable"), "Error message should be clear");
  });

  // Test failure when clipboard.writeText rejects (e.g. permission denied)
  await check("copyToClipboard throws clear error when writeText rejects", async () => {
    mockNavigator({
      writeText: async () => {
        throw new Error("Permission denied by user");
      }
    });
    let errorCaught = null;
    try {
      await copyToClipboard("2026-10-05");
    } catch (err) {
      errorCaught = err;
    }
    assert(errorCaught !== null, "Should have thrown an error");
    assert.strictEqual(errorCaught.message, "Permission denied by user");
  });

  console.log(`\nResults: ${passed}/${total} tests passed.`);
  if (passed !== total) {
    process.exit(1);
  }
}

runAsyncTests();
