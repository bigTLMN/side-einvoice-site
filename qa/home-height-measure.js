/**
 * Measure full page height at 390×844 before (5b703a8) vs after (HEAD).
 * Usage: node qa/home-height-measure.js --before http://127.0.0.1:8821 --after http://127.0.0.1:8820
 */
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

function arg(name, def) {
  const i = process.argv.indexOf("--" + name);
  return i >= 0 ? process.argv[i + 1] : def;
}

const beforeBase = (arg("before", "http://127.0.0.1:8821") || "").replace(/\/$/, "");
const afterBase = (arg("after", "http://127.0.0.1:8820") || "").replace(/\/$/, "");
const afterSha = execSync("git rev-parse HEAD", { encoding: "utf8" }).trim();
const beforeSha = "5b703a8cf843fdad1c8be3bbbedf3ebbb895f6b6";
const OUT = path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "home-height");
fs.mkdirSync(OUT, { recursive: true });

const chrome = [
  process.env.CHROME,
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
].filter(Boolean).find((p) => fs.existsSync(p));

async function measure(page, base) {
  await page.goto(base + "/", { waitUntil: "networkidle", timeout: 45000 });
  await page.waitForTimeout(500);
  return page.evaluate(() => {
    const doc = document.documentElement;
    const body = document.body;
    const tools = document.querySelector(".sec-home-tools");
    const toolsRect = tools ? tools.getBoundingClientRect() : null;
    return {
      viewport: { w: window.innerWidth, h: window.innerHeight },
      scrollHeight: Math.max(doc.scrollHeight, body.scrollHeight),
      offsetHeight: Math.max(doc.offsetHeight, body.offsetHeight),
      clientHeight: doc.clientHeight,
      toolsBlockHeight: toolsRect ? Math.round(toolsRect.height) : null,
      toolsBlockTop: toolsRect ? Math.round(toolsRect.top + window.scrollY) : null,
    };
  });
}

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: chrome, args: ["--no-sandbox"] });
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, colorScheme: "light" });
  const page = await ctx.newPage();
  const before = await measure(page, beforeBase);
  const after = await measure(page, afterBase);
  const report = {
    viewport: "390x844",
    deviceScaleFactor: 1,
    theme: "light",
    before_sha: beforeSha,
    after_sha: afterSha,
    before_base: beforeBase,
    after_base: afterBase,
    before,
    after,
    delta_scrollHeight: after.scrollHeight - before.scrollHeight,
    delta_pct: before.scrollHeight
      ? Number((((after.scrollHeight - before.scrollHeight) / before.scrollHeight) * 100).toFixed(2))
      : null,
    measured_at: new Date().toISOString(),
  };
  const outFile = path.join(OUT, `${afterSha.slice(0, 12)}-vs-5b703a8.json`);
  fs.writeFileSync(outFile, JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
  console.log("WROTE", outFile);
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
