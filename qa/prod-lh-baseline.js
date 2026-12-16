/**
 * Read-only Lighthouse baseline against production (GET load only).
 * Usage: node qa/prod-lh-baseline.js [runs=3]
 */
const fs = require("fs");
const path = require("path");
const { spawnSync, execSync } = require("child_process");

const RUNS = Math.max(1, Math.min(5, parseInt(process.argv[2] || "3", 10) || 3));
const base = "https://einvoice.tmfdesk.com";
const sha = execSync("git rev-parse HEAD", { encoding: "utf8" }).trim();
const OUT = path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "lighthouse", `${sha.slice(0, 12)}-prod-baseline`);
fs.mkdirSync(OUT, { recursive: true });
const chrome = [
  process.env.CHROME,
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
].filter(Boolean).find((p) => fs.existsSync(p));
const lh = path.join(__dirname, "..", "node_modules", "lighthouse", "cli", "index.js");
const pages = ["/", "/tools/", "/tools/newebpay-tradeinfo/", "/articles/ecpay-checkmacvalue-guide/"];

function extractLcpElement(audits) {
  const insight = audits["lcp-breakdown-insight"];
  const items = (insight && insight.details && insight.details.items) || [];
  for (const it of items) {
    if (it && it.type === "node") return [it.selector, it.nodeLabel].filter(Boolean).join(" | ");
  }
  return "";
}

const summary = {
  label: "prod-baseline-readonly",
  note: "GET load only; no production settings changed",
  base,
  measured_from_commit: sha,
  runs_per_page: RUNS,
  created_at: new Date().toISOString(),
  runs: [],
  cpu_warnings: [],
};

for (const p of pages) {
  const slug = p === "/" ? "home" : p.replace(/^\/|\/$/g, "").replace(/\//g, "_");
  for (let i = 1; i <= RUNS; i++) {
    const outBase = path.join(OUT, `${slug}-run${i}`);
    const url = base + p;
    console.log("PROD LH", url, "run", i);
    const r = spawnSync(process.execPath, [
      lh, url,
      "--only-categories=performance,accessibility,best-practices,seo",
      "--form-factor=mobile", "--screenEmulation.mobile",
      "--output=json", "--output=html", `--output-path=${outBase}`,
      `--chrome-path=${chrome}`, "--quiet",
      "--chrome-flags=--headless --no-sandbox",
    ], { encoding: "utf8", maxBuffer: 40 * 1024 * 1024 });
    if (r.status !== 0) {
      console.error(r.stderr || r.stdout);
      continue;
    }
    const found = [`${outBase}.report.json`, `${outBase}.json`].find((f) => fs.existsSync(f));
    if (!found) continue;
    const data = JSON.parse(fs.readFileSync(found, "utf8"));
    const cats = data.categories || {};
    const audits = data.audits || {};
    const warns = (data.runWarnings || []).map((w) => (typeof w === "string" ? w : w.message || String(w)));
    warns.filter((m) => /CPU|throttl|slow/i.test(m)).forEach((m) => summary.cpu_warnings.push(m));
    const row = {
      path: p, run: i,
      performance: Math.round((cats.performance?.score || 0) * 100),
      accessibility: Math.round((cats.accessibility?.score || 0) * 100),
      tbt: audits["total-blocking-time"]?.numericValue,
      lcp: audits["largest-contentful-paint"]?.numericValue,
      lcpElement: extractLcpElement(audits),
      benchmarkIndex: data.environment?.benchmarkIndex,
      runWarnings: warns,
    };
    summary.runs.push(row);
    console.log(JSON.stringify(row));
  }
}
fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(summary, null, 2));
console.log("WROTE", path.join(OUT, "summary.json"));
