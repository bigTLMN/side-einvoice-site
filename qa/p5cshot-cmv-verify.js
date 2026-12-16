/** Supplemental CMV verify match/mismatch screenshots. */
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

const BASE = (process.env.BASE || "http://127.0.0.1:8820").replace(/\/$/, "");
const OUT = process.env.P5CSHOT_OUT || path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "p5c-screenshots");
const chrome = [
  process.env.CHROME,
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
].filter(Boolean).find((p) => fs.existsSync(p));
let sha = "unknown";
try { sha = execSync("git rev-parse HEAD", { encoding: "utf8" }).trim(); } catch (_) {}

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: chrome, args: ["--no-sandbox"] });
  const combos = [
    { w: 390, h: 844, tag: "mobile390", theme: "light", dsf: 1 },
    { w: 320, h: 720, tag: "mobile320", theme: "light", dsf: 1 },
    { w: 1440, h: 900, tag: "desktop1440", theme: "light", dsf: 1 },
    { w: 390, h: 844, tag: "mobile390", theme: "dark", dsf: 1 },
  ];
  for (const vp of combos) {
    const ctx = await browser.newContext({ viewport: { width: vp.w, height: vp.h }, deviceScaleFactor: vp.dsf, colorScheme: vp.theme });
    const page = await ctx.newPage();
    await page.addInitScript((t) => { try { localStorage.setItem("theme", t); } catch (e) {} document.documentElement.setAttribute("data-theme", t); }, vp.theme);
    await page.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    await page.click("[data-example]");
    await page.click("[data-run]");
    await page.waitForSelector("#cmv-result:not(:empty)", { timeout: 15000 });
    const cmvVal = (await page.locator("#cmv-result").innerText()).trim();
    console.log("cmvVal len", cmvVal.length, vp.tag, vp.theme);
    await page.locator('input[name=cmv-mode][value=verify]').click({ force: true });
    await page.waitForSelector("#cmv-supplied", { state: "visible", timeout: 5000 });
    await page.fill("#cmv-supplied", cmvVal);
    await page.click("[data-run]");
    await page.waitForSelector(".tk-verdict.is-ok", { timeout: 10000 });
    const match = path.join(OUT, `cmv__verify-match__${vp.tag}__${vp.theme}__dsf${vp.dsf}.png`);
    await page.screenshot({ path: match, fullPage: true });
    console.log("SHOT", path.basename(match));
    await page.fill("#cmv-supplied", "DEADBEEF_MISMATCH");
    await page.click("[data-run]");
    await page.waitForSelector(".tk-verdict.is-bad", { timeout: 10000 });
    const mism = path.join(OUT, `cmv__verify-mismatch__${vp.tag}__${vp.theme}__dsf${vp.dsf}.png`);
    await page.screenshot({ path: mism, fullPage: true });
    console.log("SHOT", path.basename(mism));
    await ctx.close();
  }
  // update manifest lightly
  const man = path.join(OUT, "manifest.json");
  if (fs.existsSync(man)) {
    const m = JSON.parse(fs.readFileSync(man, "utf8"));
    m.files = fs.readdirSync(OUT).filter((f) => f.endsWith(".png"));
    m.count = m.files.length;
    m.commit_sha = sha;
    m.cmv_verify_supplement = true;
    m.updated_at = new Date().toISOString();
    fs.writeFileSync(man, JSON.stringify(m, null, 2));
  }
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
