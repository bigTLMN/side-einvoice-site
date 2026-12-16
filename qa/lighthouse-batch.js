/**
 * Phase 5C Lighthouse batch (mobile). Writes JSON/HTML + summary.
 * Usage: node qa/lighthouse-batch.js <label> <baseUrl> [paths...]
 */
const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const label = process.argv[2] || "run";
const base = (process.argv[3] || "http://127.0.0.1:8810").replace(/\/$/, "");
const pages = process.argv.slice(4);
const defaultPages = ["/", "/articles/", "/tools/", "/tools/newebpay-tradeinfo/", "/tools/api-error-codes/"];
const list = pages.length ? pages : defaultPages;
const OUT = path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "lighthouse", label);
fs.mkdirSync(OUT, { recursive: true });

const chromeCandidates = [
  process.env.CHROME,
  "C:\\\\Program Files (x86)\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
  "C:\\\\Program Files\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
  "C:\\\\Program Files (x86)\\\\Microsoft\\\\Edge\\\\Application\\\\msedge.exe",
].filter(Boolean).map((p) => p.replace(/\\\\/g, "\\"));
const chrome = chromeCandidates.find((p) => fs.existsSync(p));
if (!chrome) {
  console.error("Chrome/Edge not found");
  process.exit(1);
}

const lh = path.join(__dirname, "..", "node_modules", "lighthouse", "cli", "index.js");
const summary = { label, base, chrome, runs: [], created_at: new Date().toISOString() };

function median(arr) {
  const a = arr.slice().sort((x, y) => x - y);
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

for (const p of list) {
  const url = base + p;
  const slug = p === "/" ? "home" : p.replace(/^\/|\/$/g, "").replace(/\//g, "_");
  const scores = [];
  for (let i = 1; i <= 3; i++) {
    const jsonOut = path.join(OUT, `${slug}-run${i}.json`);
    const htmlOut = path.join(OUT, `${slug}-run${i}.html`);
    const args = [
      lh, url,
      "--only-categories=performance,accessibility,best-practices,seo",
      "--form-factor=mobile",
      "--screenEmulation.mobile",
      "--output=json", "--output=html",
      `--output-path=${path.join(OUT, `${slug}-run${i}`)}`,
      `--chrome-path=${chrome}`,
      "--quiet",
      "--chrome-flags=--headless --no-sandbox",
    ];
    console.log("LH", label, url, "run", i);
    const r = spawnSync(process.execPath, args, { encoding: "utf8", maxBuffer: 20 * 1024 * 1024 });
    if (r.status !== 0) {
      console.error(r.stderr || r.stdout || "lighthouse failed");
      scores.push(null);
      continue;
    }
    // lighthouse writes .report.json / .report.html when output-path has no ext with multiple outputs
    let data;
    const candidates = [
      jsonOut,
      path.join(OUT, `${slug}-run${i}.report.json`),
      path.join(OUT, `${slug}-run${i}.json`),
    ];
    const found = candidates.find((f) => fs.existsSync(f));
    if (!found) {
      console.error("missing report for", slug, i, fs.readdirSync(OUT).filter((n) => n.includes(slug)).slice(0, 10));
      scores.push(null);
      continue;
    }
    data = JSON.parse(fs.readFileSync(found, "utf8"));
    const cats = data.categories || {};
    const audits = data.audits || {};
    const row = {
      path: p,
      run: i,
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
      file: path.basename(found),
    };
    scores.push(row.performance);
    summary.runs.push(row);
    console.log(JSON.stringify(row));
  }
  const ok = scores.filter((x) => x != null);
  summary[`median_${slug}`] = ok.length ? median(ok) : null;
  summary[`runs_${slug}`] = scores;
}

fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(summary, null, 2));
console.log("WROTE", path.join(OUT, "summary.json"));
console.log(JSON.stringify({
  label,
  medians: Object.fromEntries(Object.entries(summary).filter(([k]) => k.startsWith("median_"))),
}, null, 2));
