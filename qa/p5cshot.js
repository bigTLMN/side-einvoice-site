/**
 * Phase 5C screenshots → artifacts/p5c-screenshots/ then zip externally.
 * Usage: BASE=http://127.0.0.1:8810 P5CSHOT_OUT=... node qa/p5cshot.js
 * Filenames: page__state__viewport__theme__dsfN.png
 * 注意：截圖目錄請用 P5CSHOT_OUT。p5cqa 結果檔請用 P5CQA_OUT。兼容舊變數 OUT，但若 OUT 指向檔案會報錯。
 */
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

const BASE = (process.env.BASE || "http://127.0.0.1:8810").replace(/\/$/, "");
function resolveShotDir() {
  const preferred = process.env.P5CSHOT_OUT;
  const legacy = process.env.OUT;
  const fallback = path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "p5c-screenshots");
  const candidate = preferred || legacy || fallback;
  try {
    if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) {
      console.error(
        "EISDIR-risk: P5CSHOT_OUT/OUT 指向檔案「" + candidate + "」。" +
        "p5cshot 需要資料夾路徑；請用 P5CSHOT_OUT=<dir>，p5cqa 請改用 P5CQA_OUT=<file.json>。"
      );
      process.exit(1);
    }
  } catch (e) {
    if (e && e.code !== "ENOENT") throw e;
  }
  return candidate;
}
const OUT = resolveShotDir();
fs.mkdirSync(OUT, { recursive: true });

let commitSha = "unknown";
try { commitSha = execSync("git rev-parse HEAD", { encoding: "utf8" }).trim(); } catch (_) {}

const chromeCandidates = [
  process.env.CHROME,
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
].filter(Boolean);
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

async function safeClick(page, sel) {
  const loc = page.locator(sel).first();
  if ((await loc.count()) === 0) return false;
  await loc.click({ timeout: 8000 }).catch(() => {});
  return true;
}

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: chrome, args: ["--no-sandbox"] });
  const themes = ["light", "dark"];
  const vps = [
    { w: 1440, h: 900, tag: "desktop1440", dsf: 1 },
    { w: 390, h: 844, tag: "mobile390", dsf: 1 },
    { w: 320, h: 720, tag: "mobile320", dsf: 1 },
  ];
  const files = [];

  for (const theme of themes) {
    for (const vp of vps) {
      const name = (...parts) => metaName([...parts, vp.tag, theme, `dsf${vp.dsf}`]);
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

      // Home after
      await page.goto(BASE + "/", { waitUntil: "networkidle" });
      await page.waitForTimeout(400);
      await shot(page, name("home", "after"));
      if (vp.w === 390 && theme === "light") {
        const el = await page.$(".sec-home-tools");
        if (el) {
          const f = path.join(OUT, name("home-tools-entry", "visible"));
          await el.screenshot({ path: f });
          files.push(path.basename(f));
        }
      }

      // Tools hub
      await page.goto(BASE + "/tools/", { waitUntil: "networkidle" });
      await page.waitForTimeout(300);
      await shot(page, name("tools-hub", "nine"));
      await page.fill("[data-tool-search]", "CheckMac").catch(() => {});
      await page.waitForTimeout(200);
      await shot(page, name("tools-hub", "search-checkmac"));
      await page.fill("[data-tool-search]", "zzzz-no-match").catch(() => {});
      await page.waitForTimeout(200);
      await shot(page, name("tools-hub", "empty"));
      await page.fill("[data-tool-search]", "").catch(() => {});
      await page.selectOption("[data-filter-provider]", "ecpay").catch(() => {});
      await page.waitForTimeout(200);
      await shot(page, name("tools-hub", "filter-ecpay"));
      await page.selectOption("[data-filter-provider]", "").catch(() => {});

      // Error codes — must click run for search success / empty
      await page.goto(BASE + "/tools/api-error-codes/", { waitUntil: "networkidle" });
      await page.waitForSelector("[data-tool=errcodes]", { timeout: 15000 });
      await shot(page, name("errcodes", "initial"));
      const q = page.locator("#err-q").first();
      if (await q.count()) {
        await q.fill("1");
        await safeClick(page, "[data-run]");
        await page.waitForTimeout(500);
        await shot(page, name("errcodes", "search-1-success"));
        await page.selectOption("[data-err-provider]", "ecpay").catch(() => {});
        await safeClick(page, "[data-run]");
        await page.waitForTimeout(400);
        await shot(page, name("errcodes", "filter-ecpay"));
        await page.selectOption("[data-err-provider]", "").catch(() => {});
        await q.fill("NO_SUCH_CODE_XYZ");
        await safeClick(page, "[data-run]");
        await page.waitForTimeout(400);
        await shot(page, name("errcodes", "empty"));
      }

      // JSON formatter states
      await page.goto(BASE + "/tools/json-formatter/", { waitUntil: "networkidle" });
      await page.waitForSelector("[data-tool=jsonfmt]", { timeout: 15000 });
      await page.fill("#jf-in", '{"a":1,"b":[1,2,3]}');
      await safeClick(page, "[data-run]");
      await page.waitForTimeout(250);
      await shot(page, name("jsonfmt", "pretty"));
      await safeClick(page, "[data-minify], button:has-text('Minify')");
      await page.waitForTimeout(250);
      await shot(page, name("jsonfmt", "minify"));
      await page.fill("#jf-in", '{"a":');
      await safeClick(page, "[data-run]");
      await page.waitForTimeout(250);
      await shot(page, name("jsonfmt", "invalid"));
      await page.fill("#jf-in", '{"a":1,"a":2}');
      await safeClick(page, "[data-run]");
      await page.waitForTimeout(250);
      await shot(page, name("jsonfmt", "dup-key"));
      await page.fill("#jf-in", '{"n":9007199254740993}');
      await safeClick(page, "[data-run]");
      await page.waitForTimeout(250);
      await shot(page, name("jsonfmt", "lossy-int"));
      await safeClick(page, "[data-clear], button:has-text('清除')");
      await page.waitForTimeout(200);
      await shot(page, name("jsonfmt", "cleared"));

      // URL codec modes
      await page.goto(BASE + "/tools/url-encode-decode/", { waitUntil: "networkidle" });
      await page.waitForSelector("[data-tool=urlcodec]", { timeout: 15000 });
      for (const mode of ["uri", "form", "ecpay", "invoice"]) {
        await page.check(`input[name=uc-mode][value=${mode}]`).catch(() => {});
        await page.check('input[name=uc-dir][value=encode]').catch(() => {});
        await page.fill("#uc-in", mode === "invoice" ? "測 試" : "a b+c !'()~");
        await safeClick(page, "[data-run]");
        await page.waitForTimeout(200);
        await shot(page, name("urlcodec", `encode-${mode}`));
      }
      await page.check('input[name=uc-mode][value=uri]').catch(() => {});
      await page.check('input[name=uc-dir][value=decode]').catch(() => {});
      await page.fill("#uc-in", "a%G1");
      await safeClick(page, "[data-run]");
      await page.waitForTimeout(250);
      await shot(page, name("urlcodec", "illegal-percent"));

      // TradeSha + steps
      await page.goto(BASE + "/tools/newebpay-tradesha/", { waitUntil: "networkidle" });
      await safeClick(page, "[data-example]");
      await safeClick(page, "[data-run]");
      await page.waitForSelector("#ts-result:not(:empty)", { timeout: 12000 }).catch(() => {});
      await shot(page, name("tradesha", "after-calc"));
      const steps = page.locator("[data-steps-wrap], details.tk-steps").first();
      if (await steps.count()) {
        await steps.evaluate((el) => { if ("open" in el) el.open = true; }).catch(() => {});
        await page.waitForTimeout(200);
        await shot(page, name("tradesha", "steps-open"));
      }

      // Invreq + items table readability at 320
      await page.goto(BASE + "/tools/ecpay-invoice-request/", { waitUntil: "networkidle" });
      await safeClick(page, "[data-example]");
      await safeClick(page, "[data-run]");
      await page.waitForSelector("#inv-aes:not(:empty)", { timeout: 20000 }).catch(() => {});
      await shot(page, name("invreq", "after-gen"));

      // AES encrypt/decrypt
      await page.goto(BASE + "/tools/ecpay-invoice-aes/", { waitUntil: "networkidle" });
      await safeClick(page, "[data-example]");
      await safeClick(page, "[data-run]");
      await page.waitForTimeout(500);
      await shot(page, name("aes", "after-run"));

      // Webhook
      await page.goto(BASE + "/tools/webhook-inspector/", { waitUntil: "networkidle" });
      await safeClick(page, "[data-example]");
      await safeClick(page, "[data-run]");
      await page.waitForTimeout(400);
      await shot(page, name("webhook", "after-parse"));

      await ctx.close();
    }
  }

  // Copy home-before from 5b703a8 overflow/lh artifacts if present is not feasible; mark in manifest
  const all = fs.readdirSync(OUT).filter((f) => f.endsWith(".png"));
  fs.writeFileSync(
    path.join(OUT, "manifest.json"),
    JSON.stringify({
      base: BASE,
      commit_sha: commitSha,
      created_at: new Date().toISOString(),
      note: "Filenames include viewport tag, theme, and dsf. Home-before (5b703a8) not captured in this run — see overflow/lighthouse folders for pre-change evidence.",
      files: all,
    }, null, 2)
  );
  await browser.close();
  console.log("DONE", OUT, "count=", all.length, "sha=", commitSha);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
