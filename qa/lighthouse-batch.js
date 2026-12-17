/**
 * Phase 5C Lighthouse batch (mobile). Writes JSON/HTML + summary (+ optional home trace).
 * Usage: node qa/lighthouse-batch.js <label> <baseUrl> [paths...]
 * Env: LH_RUNS=3|5|9  LH_TRACE=1  LH_SHA=<tool sha>  LH_SITE_SHA=<被測站 commit>
 *      LH_MERGE=1（若 OUT 已有 summary.json 則合併，不覆寫）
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
const RUNS = Math.max(1, Math.min(15, parseInt(process.env.LH_RUNS || "3", 10) || 3));
let sha = process.env.LH_SHA || "";
if (!sha) {
  try { sha = execSync("git rev-parse HEAD", { encoding: "utf8" }).trim(); } catch (_) { sha = "unknown"; }
}
/** 測試工具所在工作樹 commit（勿與被測站混淆） */
const toolCommitSha = sha;
/** 被測站 commit（正式站基準請設 LH_SITE_SHA=5b703a8…） */
const siteCommitSha = process.env.LH_SITE_SHA || process.env.PROD_COMMIT || "";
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
const summaryPath = path.join(OUT, "summary.json");
const merge = process.env.LH_MERGE === "1" || process.env.LH_MERGE === "true";

function emptySummary() {
  return {
    label,
    commit_sha: sha,
    tool_commit_sha: toolCommitSha,
    site_commit_sha: siteCommitSha || null,
    base,
    chrome,
    runs_per_page: RUNS,
    runs: [],
    cpu_warnings: [],
    created_at: new Date().toISOString(),
  };
}

let summary = emptySummary();
if (merge && fs.existsSync(summaryPath)) {
  try {
    const prev = JSON.parse(fs.readFileSync(summaryPath, "utf8"));
    if (prev && Array.isArray(prev.runs)) {
      summary = prev;
      summary.label = label;
      summary.commit_sha = sha;
      summary.tool_commit_sha = toolCommitSha;
      summary.site_commit_sha = siteCommitSha || summary.site_commit_sha || null;
      summary.base = base;
      summary.chrome = chrome;
      summary.runs_per_page = RUNS;
      if (!Array.isArray(summary.cpu_warnings)) summary.cpu_warnings = [];
      summary.updated_at = new Date().toISOString();
      console.log("MERGE existing summary.json runs=", summary.runs.length);
    }
  } catch (e) {
    console.error("WARN: could not merge summary.json, starting fresh:", e.message);
    summary = emptySummary();
  }
}

function median(arr) {
  const a = arr.slice().sort((x, y) => x - y);
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

function warnMessages(data) {
  // Lighthouse 13.x uses runWarnings (not runtimeWarnings)
  const raw = data.runWarnings || data.runtimeWarnings || [];
  if (!Array.isArray(raw)) return [];
  return raw.map((w) => (typeof w === "string" ? w : (w && w.message) || String(w)));
}

function extractLcpElement(audits) {
  // LH 13.x no longer ships largest-contentful-paint-element; node is under lcp-breakdown-insight
  const legacy = audits["largest-contentful-paint-element"];
  if (legacy && legacy.displayValue) return String(legacy.displayValue);
  const insight = audits["lcp-breakdown-insight"];
  const items = (insight && insight.details && insight.details.items) || [];
  for (const it of items) {
    if (it && it.type === "node") {
      const bits = [it.selector, it.nodeLabel, it.snippet].filter(Boolean);
      return bits.join(" | ");
    }
  }
  return "";
}

function extractCpu(data) {
  const notes = [];
  const env = data.environment || {};
  if (env.benchmarkIndex != null) notes.push({ type: "benchmarkIndex", value: env.benchmarkIndex });
  for (const msg of warnMessages(data)) {
    notes.push({ type: "runWarning", message: msg });
    if (/CPU|throttl|slow/i.test(msg)) summary.cpu_warnings.push(msg);
  }
  return { benchmarkIndex: env.benchmarkIndex, notes, hostUserAgent: env.hostUserAgent || "" };
}

function writeSummaries(slug) {
  // Per-page file so 逐頁呼叫不會只剩最後一頁
  if (slug) {
    const pageRuns = summary.runs.filter((r) => {
      const s = r.path === "/" ? "home" : String(r.path || "").replace(/^\/|\/$/g, "").replace(/\//g, "_");
      return s === slug;
    });
    const pageSummary = {
      label,
      commit_sha: sha,
      base,
      slug,
      runs_per_page: RUNS,
      runs: pageRuns,
      median: pageRuns.length ? median(pageRuns.map((r) => r.performance).filter((x) => x != null)) : null,
      cpu_warnings: summary.cpu_warnings.slice(),
      written_at: new Date().toISOString(),
    };
    fs.writeFileSync(path.join(OUT, `summary-${slug}.json`), JSON.stringify(pageSummary, null, 2));
  }
  fs.writeFileSync(summaryPath, JSON.stringify(summary, null, 2));
}

for (const p of list) {
  const url = base + p;
  const slug = p === "/" ? "home" : p.replace(/^\/|\/$/g, "").replace(/\//g, "_");
  // Drop prior rows for this path when re-running the same page in merge mode
  if (merge) {
    summary.runs = summary.runs.filter((r) => r.path !== p);
    Object.keys(summary).forEach((k) => {
      if (k === `median_${slug}` || k === `runs_${slug}` || k === `benchmark_${slug}`) delete summary[k];
    });
  }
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
    // LH_TRACE=1：首頁第 1 次 run 儲存 assets／trace；或 LH_TRACE_PAGES=/path1,/path2 指定頁面
    const tracePages = (process.env.LH_TRACE_PAGES || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const wantTrace = i === 1 && (
      process.env.LH_TRACE === "1" && (p === "/" || tracePages.includes(p))
      || (tracePages.length > 0 && tracePages.includes(p))
    );
    if (wantTrace) {
      args.push("--save-assets");
    }
    console.log("LH", label, sha.slice(0, 7), url, "run", i, wantTrace ? "TRACE" : "");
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
    if (wantTrace) {
      // Lighthouse 13：--save-assets 會在 report 旁產生 .trace.json 或 assets 目錄
      const traceCandidates = [
        `${outBase}.trace.json`,
        `${outBase}-0.trace.json`,
        path.join(OUT, `${slug}-run${i}.trace.json`),
        path.join(`${outBase}.report.html`, "..", `${path.basename(outBase)}-0.trace.json`),
      ];
      let saved = false;
      for (const t of traceCandidates) {
        if (fs.existsSync(t)) {
          const dest = path.join(OUT, `${slug}-run${i}.trace.json`);
          if (path.resolve(t) !== path.resolve(dest)) fs.copyFileSync(t, dest);
          console.log("TRACE_SAVED", dest);
          saved = true;
          break;
        }
      }
      // 掃描 OUT 內剛產生的 trace
      if (!saved) {
        const hits = fs.readdirSync(OUT).filter((f) => f.endsWith(".trace.json") && f.includes(slug));
        if (hits.length) console.log("TRACE_FOUND", hits.join(","));
        else console.warn("TRACE_MISSING for", slug, "(LH_TRACE requested but no .trace.json produced)");
      }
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
      lcpElement: extractLcpElement(audits),
      serverResponse: audits["server-response-time"]?.numericValue,
      mainthread: audits["mainthread-work-breakdown"]?.numericValue,
      benchmarkIndex: cpu.benchmarkIndex,
      runWarnings: warnMessages(data),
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
  writeSummaries(slug);
}

writeSummaries(null);
console.log("WROTE", summaryPath);
console.log(JSON.stringify({
  label,
  commit_sha: sha,
  tool_commit_sha: toolCommitSha,
  site_commit_sha: siteCommitSha || null,
  cpu_warnings: summary.cpu_warnings,
  medians: Object.fromEntries(Object.entries(summary).filter(([k]) => k.startsWith("median_"))),
}, null, 2));
