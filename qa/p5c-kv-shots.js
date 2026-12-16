/**
 * Item d screenshots: CheckMacValue / TradeInfo param tables at 320 & 390, light/dark.
 * Also assert page overflow === 0 after load+example.
 */
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

const BASE = (process.env.BASE || "http://127.0.0.1:8820").replace(/\/$/, "");
const OUT = process.env.P5CSHOT_OUT || path.join(
  __dirname, "..", "..", "side-einvoice-phase5c-artifacts", "p5c-screenshots", "kv-table-fix2"
);
fs.mkdirSync(OUT, { recursive: true });
let sha = "unknown";
try { sha = execSync("git rev-parse HEAD", { encoding: "utf8", cwd: path.join(__dirname, "..", "..", "side-einvoice-phase5c") }).trim(); } catch (_) {}

const chrome = [
  process.env.CHROME,
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
].filter(Boolean).find((p) => fs.existsSync(p));

async function overflow(page) {
  return page.evaluate(() => {
    const doc = document.documentElement;
    const body = document.body;
    const vw = window.innerWidth;
    return {
      vw,
      scrollWidth: doc.scrollWidth,
      bodyScrollWidth: body.scrollWidth,
      overflow: doc.scrollWidth > vw + 1 || body.scrollWidth > vw + 1,
    };
  });
}

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: chrome, args: ["--no-sandbox"] });
  const pages = [
    { slug: "cmv", path: "/tools/ecpay-checkmacvalue/", prep: async (p) => {
      await p.click("[data-fmt='table']");
      await p.click("[data-example]");
      await p.waitForSelector(".tk-kv-wrap .tk-kv:visible, #cmv-p-table:not([hidden]) .tk-kv", { timeout: 8000 });
      // 確保表格面板可見
      await p.locator("#cmv-p-table").waitFor({ state: "visible", timeout: 8000 });
    }},
    { slug: "tradeinfo", path: "/tools/newebpay-tradeinfo/", prep: async (p) => {
      await p.click("[data-fmt='table']");
      await p.click("[data-example]");
      await p.locator("#ti-p-table").waitFor({ state: "visible", timeout: 8000 });
    }},
  ];
  const vps = [{ w: 320, h: 720 }, { w: 390, h: 844 }];
  const themes = ["light", "dark"];
  const report = { commit_sha: sha, base: BASE, shots: [], overflows: [] };

  for (const theme of themes) {
    for (const vp of vps) {
      const ctx = await browser.newContext({
        viewport: { width: vp.w, height: vp.h },
        deviceScaleFactor: 1,
        colorScheme: theme,
      });
      const page = await ctx.newPage();
      await page.addInitScript((t) => {
        try { localStorage.setItem("theme", t); } catch (e) {}
        document.documentElement.setAttribute("data-theme", t);
      }, theme);

      for (const tool of pages) {
        await page.goto(BASE + tool.path, { waitUntil: "networkidle", timeout: 45000 });
        await tool.prep(page);
        const m = await overflow(page);
        const name = `${tool.slug}__kv-table__mobile${vp.w}__${theme}__dsf1.png`;
        const file = path.join(OUT, name);
        // 參數表區域截圖（外層捲動容器）
        const wrap = page.locator(".tk-kv-wrap").first();
        await wrap.screenshot({ path: file });
        const full = path.join(OUT, name.replace(".png", "__full.png"));
        await page.screenshot({ path: full, fullPage: true });
        const row = { name, ...m, theme, viewport: vp.w, path: tool.path };
        report.shots.push(row);
        report.overflows.push(row);
        console.log(JSON.stringify(row));
        if (m.overflow) {
          console.error("OVERFLOW", name);
        }
      }
      await ctx.close();
    }
  }

  fs.writeFileSync(path.join(OUT, "manifest.json"), JSON.stringify(report, null, 2));
  await browser.close();
  const bad = report.overflows.filter((r) => r.overflow);
  console.log("WROTE", OUT, "overflow_fail=", bad.length, "sha=", sha);
  process.exit(bad.length ? 2 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
