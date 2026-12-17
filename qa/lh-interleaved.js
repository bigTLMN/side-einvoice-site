/**
 * Interleaved Lighthouse: for each page, alternate before/after runs (9 each).
 * Usage:
 *   node qa/lh-interleaved.js --before http://127.0.0.1:8821 --after http://127.0.0.1:8820 \
 *     --before-sha 5b703a8cf843 --after-sha <fullsha> [--runs 9]
 *
 * New tools (not in before): recorded as NOT_TESTED for before.
 * Writes under artifacts/lighthouse/<after12>-interleaved-r9/
 */
const fs = require("fs");
const path = require("path");
const { spawnSync, execSync } = require("child_process");

function arg(name, def) {
  const i = process.argv.indexOf("--" + name);
  return i >= 0 ? process.argv[i + 1] : def;
}

const beforeBase = (arg("before", "http://127.0.0.1:8821") || "").replace(/\/$/, "");
const afterBase = (arg("after", "http://127.0.0.1:8820") || "").replace(/\/$/, "");
const beforeSha = arg("before-sha", "5b703a8cf843fdad1c8be3bbbedf3ebbb895f6b6");
const afterSha = arg("after-sha", "") || execSync("git rev-parse HEAD", { encoding: "utf8" }).trim();
const RUNS = Math.max(3, parseInt(arg("runs", process.env.LH_RUNS || "9"), 10) || 9);
const short = afterSha.slice(0, 12);
const artifactsRoot = process.env.LH_ARTIFACTS_ROOT
  || path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts");
const outLabel = process.env.LH_OUT_LABEL || `${short}-interleaved-r${RUNS}`;
const OUT = path.join(artifactsRoot, "lighthouse", outLabel);
fs.mkdirSync(OUT, { recursive: true });

const chrome = [
  process.env.CHROME,
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
].filter(Boolean).find((p) => fs.existsSync(p));
if (!chrome) { console.error("no chrome"); process.exit(1); }
const lh = path.join(__dirname, "..", "node_modules", "lighthouse", "cli", "index.js");

// 電子發票 API 封包產生器在 Phase 5B（5b703a8）已存在，必須納入 before／after。
const sharedPages = [
  "/",
  "/articles/",
  "/articles/ecpay-checkmacvalue-guide/",
  "/tools/",
  "/tools/ecpay-checkmacvalue/",
  "/tools/ecpay-invoice-aes/",
  "/tools/ecpay-invoice-request/",
  "/tools/newebpay-tradeinfo/",
  "/tools/newebpay-tradesha/",
  "/tools/webhook-inspector/",
];
// Phase 5C 真正新增的工具（5b703a8 無 before）
const newOnlyPages = [
  "/tools/api-error-codes/",
  "/tools/json-formatter/",
  "/tools/url-encode-decode/",
];

function slugOf(p) {
  return p === "/" ? "home" : p.replace(/^\/|\/$/g, "").replace(/\//g, "_");
}

function warnMessages(data) {
  const raw = data.runWarnings || data.runtimeWarnings || [];
  if (!Array.isArray(raw)) return [];
  return raw.map((w) => (typeof w === "string" ? w : (w && w.message) || String(w)));
}

function extractLcpElement(audits) {
  const legacy = audits["largest-contentful-paint-element"];
  if (legacy && legacy.displayValue) return String(legacy.displayValue);
  const insight = audits["lcp-breakdown-insight"];
  const items = (insight && insight.details && insight.details.items) || [];
  for (const it of items) {
    if (it && it.type === "node") {
      return [it.selector, it.nodeLabel, it.snippet].filter(Boolean).join(" | ");
    }
  }
  return "";
}

function median(arr) {
  const a = arr.filter((x) => x != null).slice().sort((x, y) => x - y);
  if (!a.length) return null;
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

function runOnce(base, sha, pagePath, runIndex, side) {
  const slug = slugOf(pagePath);
  const outBase = path.join(OUT, `${side}-${slug}-run${runIndex}`);
  const url = base + pagePath;
  const args = [
    lh, url,
    "--only-categories=performance,accessibility,best-practices,seo",
    "--form-factor=mobile",
    "--screenEmulation.mobile",
    "--output=json", "--output=html",
    `--output-path=${outBase}`,
    `--chrome-path=${chrome}`,
    "--quiet",
    "--chrome-flags=--headless --no-sandbox",
  ];
  console.log("LH", side, sha.slice(0, 7), url, "run", runIndex);
  const r = spawnSync(process.execPath, args, { encoding: "utf8", maxBuffer: 40 * 1024 * 1024 });
  if (r.status !== 0) {
    console.error(r.stderr || r.stdout || "lh fail");
    return null;
  }
  const found = [`${outBase}.report.json`, `${outBase}.json`].find((f) => fs.existsSync(f));
  if (!found) return null;
  const data = JSON.parse(fs.readFileSync(found, "utf8"));
  const cats = data.categories || {};
  const audits = data.audits || {};
  const env = data.environment || {};
  const warns = warnMessages(data);
  return {
    side,
    path: pagePath,
    run: runIndex,
    commit_sha: sha,
    performance: Math.round((cats.performance?.score || 0) * 100),
    accessibility: Math.round((cats.accessibility?.score || 0) * 100),
    bestPractices: Math.round((cats["best-practices"]?.score || 0) * 100),
    seo: Math.round((cats.seo?.score || 0) * 100),
    fcp: audits["first-contentful-paint"]?.numericValue,
    lcp: audits["largest-contentful-paint"]?.numericValue,
    tbt: audits["total-blocking-time"]?.numericValue,
    cls: audits["cumulative-layout-shift"]?.numericValue,
    si: audits["speed-index"]?.numericValue,
    lcpElement: extractLcpElement(audits),
    benchmarkIndex: env.benchmarkIndex,
    runWarnings: warns,
    cpu_slow: warns.some((m) => /CPU|throttl|slow/i.test(m)),
    file: path.basename(found),
  };
}

const summary = {
  label: `interleaved-r${RUNS}`,
  before_sha: beforeSha,
  after_sha: afterSha,
  before_base: beforeBase,
  after_base: afterBase,
  runs_per_side: RUNS,
  created_at: new Date().toISOString(),
  runs: [],
  pages: {},
  not_tested_before: newOnlyPages.slice(),
  cpu_warnings: [],
};

for (const p of sharedPages) {
  const pageKey = slugOf(p);
  const beforeScores = [];
  const afterScores = [];
  const beforeRows = [];
  const afterRows = [];
  for (let i = 1; i <= RUNS; i++) {
    // interleave: after then before (or alternate starting with after on odd)
    const order = i % 2 === 1
      ? [["after", afterBase, afterSha], ["before", beforeBase, beforeSha]]
      : [["before", beforeBase, beforeSha], ["after", afterBase, afterSha]];
    for (const [side, base, sha] of order) {
      const row = runOnce(base, sha, p, i, side);
      if (!row) continue;
      summary.runs.push(row);
      if (row.cpu_slow) summary.cpu_warnings.push({ path: p, side, run: i, message: row.runWarnings.find((m) => /CPU|throttl|slow/i.test(m)) });
      if (side === "before") { beforeScores.push(row.performance); beforeRows.push(row); }
      else { afterScores.push(row.performance); afterRows.push(row); }
      console.log(JSON.stringify({ path: p, side, run: i, perf: row.performance, tbt: row.tbt, bench: row.benchmarkIndex, lcpEl: (row.lcpElement || "").slice(0, 80) }));
      fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(summary, null, 2));
    }
  }
  summary.pages[pageKey] = {
    path: p,
    before_median: median(beforeScores),
    after_median: median(afterScores),
    before_runs: beforeScores,
    after_runs: afterScores,
    before_tbt_median: median(beforeRows.map((r) => r.tbt)),
    after_tbt_median: median(afterRows.map((r) => r.tbt)),
    before_bench_median: median(beforeRows.map((r) => r.benchmarkIndex)),
    after_bench_median: median(afterRows.map((r) => r.benchmarkIndex)),
    delta_perf_median: (median(afterScores) != null && median(beforeScores) != null)
      ? median(afterScores) - median(beforeScores) : null,
  };
}

for (const p of newOnlyPages) {
  const pageKey = slugOf(p);
  const afterScores = [];
  const afterRows = [];
  for (let i = 1; i <= RUNS; i++) {
    const row = runOnce(afterBase, afterSha, p, i, "after");
    if (!row) continue;
    summary.runs.push(row);
    afterScores.push(row.performance);
    afterRows.push(row);
    console.log(JSON.stringify({ path: p, side: "after", run: i, perf: row.performance, note: "NO_BEFORE" }));
    fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(summary, null, 2));
  }
  summary.pages[pageKey] = {
    path: p,
    before_median: null,
    after_median: median(afterScores),
    before_runs: "NOT_TESTED",
    after_runs: afterScores,
    before_status: "NOT_TESTED",
    reason: "tool did not exist at 5b703a8",
    after_tbt_median: median(afterRows.map((r) => r.tbt)),
    after_bench_median: median(afterRows.map((r) => r.benchmarkIndex)),
  };
}

fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(summary, null, 2));
console.log("WROTE", path.join(OUT, "summary.json"));
console.log(JSON.stringify({ after_sha: afterSha, pages: Object.fromEntries(Object.entries(summary.pages).map(([k, v]) => [k, { before: v.before_median, after: v.after_median, delta: v.delta_perf_median }])), cpu: summary.cpu_warnings.length }, null, 2));
