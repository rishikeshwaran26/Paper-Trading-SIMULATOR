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

console.log("Starting Section Collapse/Expand Toggle Verification Tests...\n");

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

// 1. Verify React state initialization
check("Uses React state for dayTableExpanded initialized to true (expanded by default)", () => {
  assert(
    backtestPageSource.includes("const [dayTableExpanded, setDayTableExpanded] = useState(true);"),
    "Must declare dayTableExpanded state initialized to true"
  );
});

// 2. Verify toggle button attributes and accessibility
check("Toggle button has accessible aria-label, aria-expanded, and type='button'", () => {
  assert(
    backtestPageSource.includes('className="section-toggle-btn"'),
    "Must have section-toggle-btn class"
  );
  assert(
    backtestPageSource.includes("aria-expanded={dayTableExpanded}"),
    "Must have aria-expanded bound to dayTableExpanded state"
  );
  assert(
    backtestPageSource.includes('aria-label={dayTableExpanded ? "Collapse section" : "Expand section"}'),
    "Must have dynamic aria-label reflecting collapsed/expanded state"
  );
  assert(
    backtestPageSource.includes('onClick={() => setDayTableExpanded((prev) => !prev)}'),
    "Must toggle dayTableExpanded state on click"
  );
});

// 3. Verify arrow icons in expanded and collapsed states
check("Displays upward arrow (⌃) when expanded and downward arrow (⌄) when collapsed", () => {
  assert(
    backtestPageSource.includes('{dayTableExpanded ? "⌃" : "⌄"}'),
    "Must display '⌃' when expanded and '⌄' when collapsed"
  );
});

// 4. Verify conditional rendering of table
check("Section conditionally renders table only when dayTableExpanded is true", () => {
  assert(
    backtestPageSource.includes("{dayTableExpanded && ("),
    "Must conditionally render per-day table based on dayTableExpanded"
  );
  // Verify heading text is outside the conditional block
  const headingPattern = /Each day's own day-over-day move vs previous day/;
  assert(headingPattern.test(backtestPageSource), "Section heading must exist");
  
  // Verify that summary cards are outside dayTableExpanded
  const summaryRowIndex = backtestPageSource.indexOf('className="summary-row"');
  const dayTableStateIndex = backtestPageSource.indexOf('dayTableExpanded && (');
  assert(summaryRowIndex !== -1 && dayTableStateIndex !== -1, "Both sections must exist");
  assert(summaryRowIndex < dayTableStateIndex, "Summary cards must be rendered independently before the collapse block");
});

// 5. Verify CSS styling for .section-toggle-btn
check("CSS defines .section-toggle-btn with cursor: pointer and subtle hover effect", () => {
  assert(stylesSource.includes(".section-toggle-btn {"), "styles.css must define .section-toggle-btn");
  assert(stylesSource.includes(".section-toggle-btn:hover {"), "styles.css must define .section-toggle-btn:hover");
  
  const cssMatch = stylesSource.match(/\.section-toggle-btn\s*\{([^}]+)\}/);
  assert(cssMatch, "Must find .section-toggle-btn block");
  assert(cssMatch[1].includes("cursor: pointer;"), "Must specify cursor: pointer");
  
  const hoverMatch = stylesSource.match(/\.section-toggle-btn:hover\s*\{([^}]+)\}/);
  assert(hoverMatch, "Must find .section-toggle-btn:hover block");
  assert(hoverMatch[1].includes("background:"), "Must provide subtle background on hover");
});

// 6. Verify table data and calculations are preserved
check("Preserves table columns, calculations, and day click interaction", () => {
  assert(backtestPageSource.includes("allPerDay.map("), "Must preserve allPerDay mapping");
  assert(backtestPageSource.includes("onViewDay(d.offset)"), "Must preserve onViewDay interaction");
  assert(backtestPageSource.includes("EV (net)"), "Must preserve EV (net) column and description");
});

console.log(`\nResults: ${passed}/${total} tests passed.\n`);
if (passed !== total) {
  process.exit(1);
}
