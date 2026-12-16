/**
 * Phase 5C screenshots → artifacts/p5c-screenshots/ then zip externally.
 * Usage: BASE=http://127.0.0.1:8810 OUT=... node qa/p5cshot.js
 */
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");

const BASE = (process.env.BASE || "http://127.0.0.1:8810").replace(/\/$/, "");
const OUT = process.env.OUT || path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "p5c-screenshots");
fs.mkdirSync(OUT, { recursive: true });

const chromeCandidates = [
  process.env.CHROME,
  "C:\\\\Program Files (x86)\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
  "C:\\\\Program Files\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
  "C:\\\\Program Files (x86)\\\\Microsoft\\\\Edge\\\\Application\\\\msedge.exe",
].filter(Boolean).map((p) => p.replace(/\\\\/g, "\\"));
const chrome = chromeCandidates.find((p) => fs.existsSync(p));

function metaName(parts) {
  return parts.join("__") + ".png";
}

async function shot(page, name, fullPage = true) {
  const file = path.join(OUT, name);
  await page.screenshot({ path: file, fullPage });
  const buf = fs.readFileSync(file);
  console.log("SHOT", name, "pngW=", buf.readUInt32BE(16), "pngH=", buf.readUInt32BE(20));
}

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: chrome, args: ["--no-sandbox"] });
  const themes = ["light", "dark"];
  const vps = [
    { w: 1440, h: 900, tag: "desktop1440", dsf: 1 },
    { w: 390, h: 844, tag: "mobile390", dsf: 1 },
    { w: 320, h: 720, tag: "mobile320", dsf: 1 },
  ];

  for (const theme of themes) {
    for (const vp of vps) {
      const ctx = await browser.newContext({
        viewport: { width: vp.w, height: vp.h },
        deviceScaleFactor: vp.dsf,
        colorScheme: theme,
      });
      const page = await ctx.newPage();
      await page.addInitScript((t) => {
        try { localStorage.setItem("theme", t); } catch (e) {}
        document.documentElement.setAttribute("data-theme", t);
      }, theme);

      // Home
      await page.goto(BASE + "/", { waitUntil: "networkidle" });
      await page.waitForTimeout(400);
      await shot(page, metaName(["home", "after", vp.tag, theme, `dsf${vp.dsf}`]));
      if (vp.w === 390 && theme === "light") {
        const el = await page.$(".sec-home-tools");
        if (el) await el.screenshot({ path: path.join(OUT, metaName(["home-tools-entry", vp.tag, theme])) });
      }

      // Tools hub
      await page.goto(BASE + "/tools/", { waitUntil: "networkidle" });
      await page.waitForTimeout(300);
      await shot(page, metaName(["tools-hub", "nine", vp.tag, theme]));
      if (vp.w === 390 && theme === "light") {
        await page.fill("[data-tool-search]", "zzzz-no-match");
        await page.waitForTimeout(200);
        await shot(page, metaName(["tools-hub", "empty", vp.tag, theme]));
        await page.fill("[data-tool-search]", "");
        await page.selectOption("[data-filter-provider]", "ecpay");
        await page.waitForTimeout(200);
        await shot(page, metaName(["tools-hub", "filter-ecpay", vp.tag, theme]));
      }

      // Error codes
      await page.goto(BASE + "/tools/api-error-codes/", { waitUntil: "networkidle" });
      await page.waitForSelector("[data-tool=errcodes]", { timeout: 15000 });
      await shot(page, metaName(["errcodes", "initial", vp.tag, theme]));
      const q = page.locator("#err-q, [data-err-q], input[type=search]").first();
      if (await q.count()) {
        await q.fill("1");
        await page.waitForTimeout(400);
        await shot(page, metaName(["errcodes", "search-1", vp.tag, theme]));
        await q.fill("NO_SUCH_CODE_XYZ");
        await page.waitForTimeout(300);
        await shot(page, metaName(["errcodes", "empty", vp.tag, theme]));
      }

      // JSON formatter
      await page.goto(BASE + "/tools/json-formatter/", { waitUntil: "networkidle" });
      await page.waitForSelector("[data-tool=jsonfmt]", { timeout: 15000 });
      if (await page.locator("[data-example]").count()) {
        await page.click("[data-example]");
        await page.click("[data-run], [data-pretty], button.btn-primary");
        await page.waitForTimeout(300);
      }
      await shot(page, metaName(["jsonfmt", "pretty", vp.tag, theme]));

      // URL codec
      await page.goto(BASE + "/tools/url-encode-decode/", { waitUntil: "networkidle" });
      await page.waitForSelector("[data-tool=urlcodec]", { timeout: 15000 });
      if (await page.locator("[data-example]").count()) {
        await page.click("[data-example]");
        await page.click("[data-run], button.btn-primary");
        await page.waitForTimeout(300);
      }
      await shot(page, metaName(["urlcodec", "example", vp.tag, theme]));

      // TradeSha operated
      await page.goto(BASE + "/tools/newebpay-tradesha/", { waitUntil: "networkidle" });
      await page.click("[data-example]");
      await page.click("[data-run]");
      await page.waitForSelector("#ts-result:not(:empty)");
      await shot(page, metaName(["tradesha", "after-calc", vp.tag, theme]));

      // Invreq operated
      await page.goto(BASE + "/tools/ecpay-invoice-request/", { waitUntil: "networkidle" });
      await page.click("[data-example]");
      await page.click("[data-run]");
      await page.waitForSelector("#inv-aes:not(:empty)", { timeout: 20000 });
      await shot(page, metaName(["invreq", "after-gen", vp.tag, theme]));

      await ctx.close();
    }
  }

  fs.writeFileSync(
    path.join(OUT, "manifest.json"),
    JSON.stringify({ base: BASE, created_at: new Date().toISOString(), files: fs.readdirSync(OUT) }, null, 2)
  );
  await browser.close();
  console.log("DONE", OUT);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
