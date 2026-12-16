/**
 * Phase 5B 截圖：四個新工具 + 工具首頁，桌面／手機、深淺色。只用公開測試資料。
 * 用法：BASE=... OUT=... CHROME=... node qa/p5bshot.js
 */
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");

const BASE = process.env.BASE || "http://127.0.0.1:8797";
const OUT = process.env.OUT || path.join(__dirname, "..", "..", "side-einvoice-phase5b-artifacts", "p5b-shots");
const CHROME = process.env.CHROME ||
  (fs.existsSync("C:\\\\Program Files (x86)\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe")
    ? "C:\\\\Program Files (x86)\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe"
    : "C:\\\\Program Files (x86)\\\\Microsoft\\\\Edge\\\\Application\\\\msedge.exe");

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const exe = CHROME.replace(/\\\\/g, "\\");
  const b = await chromium.launch({ executablePath: exe, args: ["--no-sandbox"] });

  async function shot(name, w, theme, fn) {
    const ctx = await b.newContext({
      viewport: { width: w, height: w >= 900 ? 1100 : 844 },
      colorScheme: theme,
      reducedMotion: "reduce",
      deviceScaleFactor: 1,
    });
    await ctx.grantPermissions(["clipboard-read", "clipboard-write"], { origin: BASE });
    const pg = await ctx.newPage();
    await fn(pg);
    await pg.waitForTimeout(250);
    const file = path.join(OUT, name + ".png");
    await pg.screenshot({ path: file, fullPage: true });
    console.log("shot", file);
    await ctx.close();
  }

  await shot("01-tools-hub-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/", { waitUntil: "networkidle" });
  });
  await shot("01b-tools-hub-mobile-dark", 390, "dark", async (pg) => {
    await pg.goto(BASE + "/tools/", { waitUntil: "networkidle" });
  });

  await shot("02-tradeinfo-encrypt-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/newebpay-tradeinfo/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });
  await shot("03-tradeinfo-decrypt-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/newebpay-tradeinfo/", { waitUntil: "networkidle" });
    await pg.check("input[name=ti-mode][value=dec]");
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });
  await shot("04-tradeinfo-mobile-dark", 390, "dark", async (pg) => {
    await pg.goto(BASE + "/tools/newebpay-tradeinfo/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });

  await shot("05-tradesha-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/newebpay-tradesha/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });
  await shot("06-tradesha-mobile-light", 390, "light", async (pg) => {
    await pg.goto(BASE + "/tools/newebpay-tradesha/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });

  await shot("07-invreq-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-invoice-request/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });
  await shot("08-invreq-mobile-dark", 390, "dark", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-invoice-request/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });

  await shot("09-webhook-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/webhook-inspector/", { waitUntil: "networkidle" });
    await pg.locator("textarea").first().fill("RtnCode=1&RtnMsg=Paid&MerchantID=2000132&CheckMacValue=DEADBEEF");
    if (await pg.locator("[data-run]").count()) await pg.click("[data-run]");
    else if (await pg.locator("button:has-text('解析')").count()) await pg.click("button:has-text('解析')");
    await pg.waitForTimeout(300);
  });
  await shot("10-webhook-mobile-dark", 390, "dark", async (pg) => {
    await pg.goto(BASE + "/tools/webhook-inspector/", { waitUntil: "networkidle" });
    await pg.locator("textarea").first().fill('{"Status":"SUCCESS","MerchantID":"3430112","TradeInfo":"abc","TradeSha":"DEF"}');
    if (await pg.locator("[data-run]").count()) await pg.click("[data-run]");
    else if (await pg.locator("button:has-text('解析')").count()) await pg.click("button:has-text('解析')");
    await pg.waitForTimeout(300);
  });

  await shot("11-cmv-regression-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });
  await shot("12-aes-regression-desktop-dark", 1440, "dark", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-invoice-aes/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });

  await b.close();
  console.log("DONE shots ->", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
