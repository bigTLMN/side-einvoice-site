/**
 * Phase 5A 截圖：桌面與手機、深淺色。只用公開測試資料。
 * 用法：BASE=... OUT=... CHROME=... node qa/p5ashot.js
 */
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");

const BASE = process.env.BASE || "http://127.0.0.1:8796";
const OUT = process.env.OUT || path.join(__dirname, "..", "..", "side-einvoice-phase5a-artifacts", "p5a-shots");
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

  await shot("01-tools-index-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/", { waitUntil: "networkidle" });
  });
  await shot("01b-tools-index-mobile-dark", 390, "dark", async (pg) => {
    await pg.goto(BASE + "/tools/", { waitUntil: "networkidle" });
  });

  await shot("02-cmv-initial-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
  });
  await shot("03-cmv-calc-success-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });
  await shot("04-cmv-verify-match-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    await pg.check('input[name=cmv-mode][value=verify]');
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector(".tk-verdict.is-ok");
  });
  await shot("05-cmv-verify-mismatch-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    await pg.check('input[name=cmv-mode][value=verify]');
    await pg.click("[data-example]");
    await pg.fill("#cmv-supplied", "00".repeat(32));
    await pg.click("[data-run]");
    await pg.waitForSelector(".tk-verdict.is-bad");
  });
  await shot("06-cmv-masked-steps-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector(".tk-step.is-masked");
    await pg.locator(".tk-step.is-masked").first().scrollIntoViewIfNeeded();
  });
  await shot("07-cmv-error-mobile-light", 390, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    await pg.fill("#cmv-json", "{bad");
    await pg.click("[data-run]");
    await pg.waitForSelector(".tk-msg-err");
  });
  await shot("08-cmv-cleared-desktop-dark", 1440, "dark", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.click("[data-reset]");
  });

  await shot("09-aes-encrypt-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-invoice-aes/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });
  await shot("10-aes-decrypt-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-invoice-aes/", { waitUntil: "networkidle" });
    await pg.check('input[name=aes-mode][value=dec]');
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });
  await shot("11-aes-error-desktop-light", 1440, "light", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-invoice-aes/", { waitUntil: "networkidle" });
    await pg.fill("#aes-key", "short");
    await pg.fill("#aes-iv", "q9jcZX8Ib9LM8wYk");
    await pg.fill("#aes-plain", '{"Name":"Test"}');
    await pg.click("[data-run]");
    await pg.waitForSelector(".tk-msg-err");
  });
  await shot("12-aes-mobile-dark", 390, "dark", async (pg) => {
    await pg.goto(BASE + "/tools/ecpay-invoice-aes/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
  });

  await b.close();
  console.log("DONE shots ->", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
