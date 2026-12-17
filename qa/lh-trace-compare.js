/**
 * Phase 5C Final：對指定頁面各跑 1 次 before／after Lighthouse（含 --save-assets／trace）。
 * Usage:
 *   node qa/lh-trace-compare.js --before http://127.0.0.1:BEFORE --after http://127.0.0.1:AFTER \
 *     --before-sha 5b703a8cf843 --after-sha <sha>
 */
const fs = require("fs");
const path = require("path");
const { spawnSync, execSync } = require("child_process");

function arg(name, def) {
  const i = process.argv.indexOf("--" + name);
  return i >= 0 ? process.argv[i + 1] : def;
}

const beforeBase = (arg("before", "") || "").replace(/\/$/, "");
const afterBase = (arg("after", "") || "").replace(/\/$/, "");
const beforeSha = arg("before-sha", "5b703a8cf843fdad1c8be3bbbedf3ebbb895f6b6");
const afterSha = arg("after-sha", "") || execSync("git rev-parse HEAD", { encoding: "utf8" }).trim();
if (!beforeBase || !afterBase) {
  console.error("need --before and --after");
  process.exit(1);
}

const pages = [
  "/articles/ecpay-checkmacvalue-guide/",
  "/tools/newebpay-tradeinfo/",
  "/",
  "/articles/",
  "/tools/ecpay-invoice-aes/",
  "/tools/ecpay-checkmacvalue/",
];

const artifactsRoot = process.env.LH_ARTIFACTS_ROOT
  || path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "final-20261217");
const OUT = path.join(artifactsRoot, "traces", `${afterSha.slice(0, 12)}-trace-compare`);
fs.mkdirSync(OUT, { recursive: true });

const chrome = [
  process.env.CHROME,
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
].filter(Boolean).find((p) => fs.existsSync(p));
if (!chrome) { console.error("no chrome"); process.exit(1); }
const lh = path.join(__dirname, "..", "node_modules", "lighthouse", "cli", "index.js");

function slug(p) {
  return p === "/" ? "home" : p.replace(/^\/|\/$/g, "").replace(/\//g, "_");
}

function extract(data) {
  const cats = data.categories || {};
  const audits = data.audits || {};
  const env = data.environment || {};
  const insight = audits["lcp-breakdown-insight"];
  const items = (insight && insight.details && insight.details.items) || [];
  let lcpEl = "";
  for (const it of items) {
    if (it && it.type === "node") {
      lcpEl = [it.selector, it.nodeLabel, it.snippet].filter(Boolean).join(" | ");
      break;
    }
  }
  const mt = audits["mainthread-work-breakdown"];
  const mtItems = (mt && mt.details && mt.details.items) || [];
  return {
    performance: Math.round((cats.performance?.score || 0) * 100),
    lcp: audits["largest-contentful-paint"]?.numericValue,
    tbt: audits["total-blocking-time"]?.numericValue,
    cls: audits["cumulative-layout-shift"]?.numericValue,
    fcp: audits["first-contentful-paint"]?.numericValue,
    si: audits["speed-index"]?.numericValue,
    serverResponse: audits["server-response-time"]?.numericValue,
    mainthreadMs: mt?.numericValue,
    mainthreadTop: mtItems.slice(0, 8).map((x) => ({ group: x.group, duration: x.duration })),
    bootup: ((audits["bootup-time"] && audits["bootup-time"].details && audits["bootup-time"].details.items) || [])
      .slice(0, 8)
      .map((x) => ({ url: x.url, total: x.total, scripting: x.scripting })),
    network: ((audits["network-requests"] && audits["network-requests"].details && audits["network-requests"].details.items) || [])
      .slice(0, 15)
      .map((x) => ({ url: x.url, transferSize: x.transferSize, resourceType: x.resourceType })),
    lcpElement: lcpEl,
    benchmarkIndex: env.benchmarkIndex,
    thirdParty: ((audits["third-party-summary"] && audits["third-party-summary"].details && audits["third-party-summary"].details.items) || [])
      .slice(0, 8)
      .map((x) => ({ entity: x.entity, transferSize: x.transferSize, blockingTime: x.blockingTime })),
  };
}

function run(side, base, sha, pagePath) {
  const s = slug(pagePath);
  const outBase = path.join(OUT, `${side}-${s}`);
  const args = [
    lh, base + pagePath,
    "--only-categories=performance,accessibility,best-practices,seo",
    "--form-factor=mobile",
    "--screenEmulation.mobile",
    "--output=json", "--output=html",
    `--output-path=${outBase}`,
    `--chrome-path=${chrome}`,
    "--quiet",
    "--save-assets",
    "--chrome-flags=--headless --no-sandbox",
  ];
  console.log("TRACE", side, pagePath);
  const r = spawnSync(process.execPath, args, { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  if (r.status !== 0) {
    console.error(r.stderr || r.stdout || "lh fail");
    return { side, path: pagePath, commit_sha: sha, status: "FAIL", error: "lighthouse non-zero" };
  }
  const found = [`${outBase}.report.json`, `${outBase}.json`].find((f) => fs.existsSync(f));
  if (!found) return { side, path: pagePath, commit_sha: sha, status: "FAIL", error: "missing report" };
  const data = JSON.parse(fs.readFileSync(found, "utf8"));
  const metrics = extract(data);
  // locate trace
  const traces = fs.readdirSync(OUT).filter((f) => f.includes(s) && f.endsWith(".trace.json"));
  const near = [
    `${outBase}.trace.json`,
    `${outBase}-0.trace.json`,
    ...traces.map((f) => path.join(OUT, f)),
  ].find((f) => fs.existsSync(f));
  return {
    side,
    path: pagePath,
    commit_sha: sha,
    status: "PASS",
    report: path.basename(found),
    trace: near ? path.basename(near) : null,
    ...metrics,
  };
}

const summary = {
  created_at: new Date().toISOString(),
  before_sha: beforeSha,
  after_sha: afterSha,
  before_base: beforeBase,
  after_base: afterBase,
  pages: {},
  runs: [],
};

for (const p of pages) {
  const before = run("before", beforeBase, beforeSha, p);
  const after = run("after", afterBase, afterSha, p);
  summary.runs.push(before, after);
  summary.pages[slug(p)] = {
    path: p,
    before: before.status === "PASS" ? before : { status: before.status, error: before.error },
    after: after.status === "PASS" ? after : { status: after.status, error: after.error },
    delta_perf: (before.performance != null && after.performance != null)
      ? after.performance - before.performance : null,
    notes: [],
  };
  fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(summary, null, 2));
}

fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(summary, null, 2));
console.log("WROTE", path.join(OUT, "summary.json"));
const fails = summary.runs.filter((r) => r.status !== "PASS").length;
process.exit(fails ? 2 : 0);
