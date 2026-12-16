/**
 * Phase 5C Lighthouse batch (mobile). Writes JSON/HTML + summary (+ optional home trace).
 * Usage: node qa/lighthouse-batch.js <label> <baseUrl> [paths...]
 * Env: LH_RUNS=3|5  LH_TRACE=1  LH_SHA=<sha>
 */
const fs = require("fs");
const path = require("path");
const { spawnSync, execSync } = require("child_process");

const label = process.argv[2] || "run";
const base = (process.argv[3] || "http://127.0.0.1:8810").replace(/\/$/, "");
const pages = process.argv.slice(4);
const defaultPages = [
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
  "/tools/api-error-codes/",
  "/tools/json-formatter/",
  "/tools/url-encode-decode/",
];
const list = pages.length ? pages : defaultPages;
const RUNS = Math.max(3, Math.min(5, parseInt(process.env.LH_RUNS || "3", 10) || 3));
let sha = process.env.LH_SHA || "";
if (!sha) {
  try { sha = execSync("git rev-parse HEAD", { encoding: "utf8" }).trim(); } catch (_) { sha = "unknown"; }
}
const short = sha.slice(0, 12);
const OUT = path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "lighthouse", `${short}-${label}`);
fs.mkdirSync(OUT, { recursive: true });

const chromeCandidates = [
  process.env.CHROME,
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
].filter(Boolean);
const chrome = chromeCandidates.find((p) => fs.existsSync(p));
if (!chrome) {
  console.error("Chrome/Edge not found");
  process.exit(1);
}

const lh = path.join(__dirname, "..", "node_modules", "lighthouse", "cli", "index.js");
const summary = {
  label,
  commit_sha: sha,
  base,
  chrome,
  runs_per_page: RUNS,
  runs: [],
  cpu_warnings: [],
  created_at: new Date().toISOString(),
};

function median(arr) {
  const a = arr.slice().sort((x, y) => x - y);
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

function extractCpu(data) {
  const notes = [];
  const runtime = data.runtimeError || data.runtimeWarnings || [];
  const env = data.environment || {};
  if (env.benchmarkIndex != null) notes.push({ type: "benchmarkIndex", value: env.benchmarkIndex });
  const i18n = (data.i18n && data.i18n.rendererFormattedStrings) || {};
  const audits = data.audits || {};
  // Lighthouse stores CPU throttling warnings in runtimeWarnings / environment
  if (Array.isArray(data.runtimeWarnings)) {
    for (const w of data.runtimeWarnings) {
      notes.push({ type: "runtimeWarning", message: w.message || String(w) });
      if (/CPU|throttl|slow/i.test(w.message || "")) summary.cpu_warnings.push(w.message);
    }
  }
  if (audits["timing-budget"] && audits["timing-budget"].details) {
    notes.push({ type: "timing-budget", value: audits["timing-budget"].score });
  }
  return { benchmarkIndex: env.benchmarkIndex, notes, hostUserAgent: env.hostUserAgent || "" };
}

for (const p of list) {
  const url = base + p;
  const slug = p === "/" ? "home" : p.replace(/^\/|\/$/g, "").replace(/\//g, "_");
  const scores = [];
  const benches = [];
  for (let i = 1; i <= RUNS; i++) {
    const outBase = path.join(OUT, `${slug}-run${i}`);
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
    if (p === "/" && i === 1 && process.env.LH_TRACE === "1") {
      args.push(`--extra-headers={}`); // placeholder no-op; gather mode below
    }
    console.log("LH", label, sha.slice(0, 7), url, "run", i);
    const r = spawnSync(process.execPath, args, { encoding: "utf8", maxBuffer: 40 * 1024 * 1024 });
    if (r.status !== 0) {
      console.error(r.stderr || r.stdout || "lighthouse failed");
      scores.push(null);
      continue;
    }
    const candidates = [
      `${outBase}.report.json`,
      `${outBase}.json`,
      path.join(OUT, `${slug}-run${i}.json`),
    ];
    const found = candidates.find((f) => fs.existsSync(f));
    if (!found) {
      console.error("missing report for", slug, i);
      scores.push(null);
      continue;
    }
    const data = JSON.parse(fs.readFileSync(found, "utf8"));
    const cats = data.categories || {};
    const audits = data.audits || {};
    const cpu = extractCpu(data);
    if (cpu.benchmarkIndex != null) benches.push(cpu.benchmarkIndex);
    const row = {
      path: p,
      run: i,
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
      lcpElement: audits["largest-contentful-paint-element"]?.displayValue || "",
      serverResponse: audits["server-response-time"]?.numericValue,
      mainthread: audits["mainthread-work-breakdown"]?.numericValue,
      benchmarkIndex: cpu.benchmarkIndex,
      file: path.basename(found),
    };
    scores.push(row.performance);
    summary.runs.push(row);
    console.log(JSON.stringify(row));
  }
  const ok = scores.filter((x) => x != null);
  summary[`median_${slug}`] = ok.length ? median(ok) : null;
  summary[`runs_${slug}`] = scores;
  summary[`benchmark_${slug}`] = benches;
}

fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(summary, null, 2));
console.log("WROTE", path.join(OUT, "summary.json"));
console.log(JSON.stringify({
  label,
  commit_sha: sha,
  cpu_warnings: summary.cpu_warnings,
  medians: Object.fromEntries(Object.entries(summary).filter(([k]) => k.startsWith("median_"))),
}, null, 2));
