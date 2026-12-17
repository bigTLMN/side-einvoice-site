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

const softNotes = [];
async function soft(label, fn, { required = false } = {}) {
  try {
    await fn();
    return true;
  } catch (e) {
    const msg = String(e && e.message || e).slice(0, 200);
    softNotes.push({ label, required, error: msg });
    console.warn(required ? "SOFT_REQUIRED_FAIL" : "SOFT_OPTIONAL_FAIL", label, msg);
    if (required) throw e;
    return false;
  }
}
async function safeClick(page, sel, { required = false } = {}) {
  const loc = page.locator(sel).first();
  if ((await loc.count()) === 0) {
    softNotes.push({ label: "click-missing:" + sel, required, error: "selector not found" });
    console.warn(required ? "SOFT_REQUIRED_FAIL" : "SOFT_OPTIONAL_FAIL", "click-missing", sel);
    if (required) throw new Error("required click missing: " + sel);
    return false;
  }
  return soft("click:" + sel, () => loc.click({ timeout: 8000 }), { required });
}

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: chrome, args: ["--no-sandbox"] });
  const themes = ["light", "dark"];
  const vps = [
    { w: 1440, h: 900, tag: "desktop1440", dsf: 1 },
    { w: 390, h: 844, tag: "mobile390", dsf: 1 },
    { w: 320, h: 720, tag: "mobile320", dsf: 1 },
    // 交接要求含 dsf 2 或 3：僅手機 390 淺色補一組，避免爆炸成長
    { w: 390, h: 844, tag: "mobile390", dsf: 2 },
  ];
  const files = [];

  for (const theme of themes) {
    for (const vp of vps) {
      // dsf2 只跑淺色，節省時間
      if (vp.dsf > 1 && theme !== "light") continue;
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
      if (vp.w === 390 && theme === "light" && vp.dsf === 1) {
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
      await soft("tools-search-checkmac", () => page.fill("[data-tool-search]", "CheckMac"));
      await page.waitForTimeout(200);
      await shot(page, name("tools-hub", "search-checkmac"));
      await soft("tools-search-empty", () => page.fill("[data-tool-search]", "zzzz-no-match"));
      await page.waitForTimeout(200);
      await shot(page, name("tools-hub", "empty"));
      await soft("tools-search-clear", () => page.fill("[data-tool-search]", ""));
      await soft("tools-filter-ecpay", () => page.selectOption("[data-filter-provider]", "ecpay"));
      await page.waitForTimeout(200);
      await shot(page, name("tools-hub", "filter-ecpay"));
      await soft("tools-filter-clear", () => page.selectOption("[data-filter-provider]", ""));

      // Error codes — must click run for search success / empty；含「不同產品相同代碼」
      await page.goto(BASE + "/tools/api-error-codes/", { waitUntil: "networkidle" });
      await page.waitForSelector("[data-tool=errcodes]", { timeout: 15000 });
      await shot(page, name("errcodes", "initial"));
      const q = page.locator("#err-q").first();
      if (await q.count()) {
        await q.fill("1");
        await safeClick(page, "[data-run]", { required: true });
        await page.waitForTimeout(500);
        await shot(page, name("errcodes", "search-1-success"));
        // 代碼「1」跨產品（B2C 成功／統編等）— 證明同碼多產品結果
        await shot(page, name("errcodes", "same-code-multi-product"));
        await soft("err-provider-ecpay", () => page.selectOption("[data-err-provider]", "ecpay"));
        await safeClick(page, "[data-run]");
        await page.waitForTimeout(400);
        await shot(page, name("errcodes", "filter-ecpay"));
        await soft("err-provider-clear", () => page.selectOption("[data-err-provider]", ""));
        await q.fill("NO_SUCH_CODE_XYZ");
        await safeClick(page, "[data-run]", { required: true });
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
        await soft("uc-mode-" + mode, () => page.check(`input[name=uc-mode][value=${mode}]`));
        await soft("uc-dir-encode", () => page.check("input[name=uc-dir][value=encode]"));
        await page.fill("#uc-in", mode === "invoice" ? "測 試" : "a b+c !'()~");
        await safeClick(page, "[data-run]", { required: true });
        await page.waitForTimeout(200);
        await shot(page, name("urlcodec", `encode-${mode}`));
      }
      await soft("uc-mode-uri", () => page.check("input[name=uc-mode][value=uri]"));
      await soft("uc-dir-decode", () => page.check("input[name=uc-dir][value=decode]"));
      await page.fill("#uc-in", "a%G1");
      await safeClick(page, "[data-run]", { required: true });
      await page.waitForTimeout(250);
      await shot(page, name("urlcodec", "illegal-percent"));
      await soft("uc-clear", () => safeClick(page, "[data-clear], button:has-text('清除')"));
      await page.waitForTimeout(150);
      await shot(page, name("urlcodec", "cleared"));

      // CheckMacValue：計算、驗證一致／不一致、清除
      await page.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
      await safeClick(page, "[data-example]", { required: true });
      await safeClick(page, "[data-run]", { required: true });
      await soft("cmv-wait-result", () => page.waitForSelector("#cmv-result:not(:empty)", { timeout: 12000 }), { required: true });
      await shot(page, name("cmv", "after-calc"));
      const cmvVal = (await page.locator("#cmv-result").innerText().catch(() => "")).trim();
      if (cmvVal) {
        await soft("cmv-mode-verify", () => page.locator("input[name=cmv-mode][value=verify]").click({ force: true }), { required: true });
        await soft("cmv-supplied-visible", () => page.waitForSelector("#cmv-supplied", { state: "visible", timeout: 5000 }), { required: true });
        await soft("cmv-fill-match", () => page.fill("#cmv-supplied", cmvVal), { required: true });
        await safeClick(page, "[data-run]", { required: true });
        await soft("cmv-verdict-ok", () => page.waitForSelector(".tk-verdict.is-ok", { timeout: 8000 }), { required: true });
        await shot(page, name("cmv", "verify-match"));
        await soft("cmv-fill-mismatch", () => page.fill("#cmv-supplied", "DEADBEEF_MISMATCH"), { required: true });
        await safeClick(page, "[data-run]", { required: true });
        await soft("cmv-verdict-bad", () => page.waitForSelector(".tk-verdict.is-bad", { timeout: 8000 }), { required: true });
        await shot(page, name("cmv", "verify-mismatch"));
      } else {
        softNotes.push({ label: "cmv-result-empty", required: true, error: "no cmv result after calc" });
        throw new Error("cmv result empty — cannot prove verify states");
      }
      await soft("cmv-clear", () => safeClick(page, "[data-clear], button:has-text('清除')"));
      await page.waitForTimeout(150);
      await shot(page, name("cmv", "cleared"));

      // TradeInfo：加密、解密成功、清除
      await page.goto(BASE + "/tools/newebpay-tradeinfo/", { waitUntil: "networkidle" });
      await safeClick(page, "[data-example]", { required: true });
      await safeClick(page, "[data-run]", { required: true });
      await soft("ti-wait-encrypt", () => page.waitForSelector("#ti-info:not(:empty)", { timeout: 15000 }), { required: true });
      await shot(page, name("tradeinfo", "after-encrypt"));
      const tiHex = (await page.locator("#ti-info").innerText().catch(() => "")).trim();
      if (tiHex) {
        await soft("ti-mode-dec", () => page.check("input[name=ti-mode][value=dec]"), { required: true });
        await page.waitForTimeout(150);
        await soft("ti-fill-hex", () => page.fill("#ti-hex", tiHex), { required: true });
        await safeClick(page, "[data-run]", { required: true });
        await soft("ti-wait-decrypt", () => page.waitForSelector("#ti-plain:not(:empty), [data-dec-out]:not([hidden])", { timeout: 12000 }), { required: true });
        await shot(page, name("tradeinfo", "after-decrypt"));
      } else {
        throw new Error("tradeinfo encrypt empty");
      }
      await soft("ti-clear", () => safeClick(page, "[data-clear], button:has-text('清除')"));
      await page.waitForTimeout(150);
      await shot(page, name("tradeinfo", "cleared"));

      // TradeSha：計算、驗證一致／不一致、步驟展開
      await page.goto(BASE + "/tools/newebpay-tradesha/", { waitUntil: "networkidle" });
      await safeClick(page, "[data-example]", { required: true });
      await safeClick(page, "[data-run]", { required: true });
      await soft("ts-wait-result", () => page.waitForSelector("#ts-result:not(:empty)", { timeout: 12000 }), { required: true });
      await shot(page, name("tradesha", "after-calc"));
      const tsVal = (await page.locator("#ts-result").innerText().catch(() => "")).trim();
      const steps = page.locator("[data-steps-wrap], details.tk-steps").first();
      if (await steps.count()) {
        await soft("ts-steps-open", () => steps.evaluate((el) => { if ("open" in el) el.open = true; }));
        await page.waitForTimeout(200);
        await shot(page, name("tradesha", "steps-open"));
      }
      if (tsVal) {
        await soft("ts-mode-verify", () => page.check("input[name=ts-mode][value=verify]"), { required: true });
        await page.waitForTimeout(150);
        await soft("ts-fill-match", () => page.fill("#ts-supplied", tsVal), { required: true });
        await safeClick(page, "[data-run]", { required: true });
        await soft("ts-verdict-ok", () => page.waitForSelector(".tk-verdict.is-ok", { timeout: 8000 }), { required: true });
        await shot(page, name("tradesha", "verify-match"));
        await soft("ts-fill-mismatch", () => page.fill("#ts-supplied", "00".repeat(32)), { required: true });
        await safeClick(page, "[data-run]", { required: true });
        await soft("ts-verdict-bad", () => page.waitForSelector(".tk-verdict.is-bad", { timeout: 8000 }), { required: true });
        await shot(page, name("tradesha", "verify-mismatch"));
      } else {
        throw new Error("tradesha result empty");
      }

      // Invreq + items table readability at 320
      await page.goto(BASE + "/tools/ecpay-invoice-request/", { waitUntil: "networkidle" });
      await safeClick(page, "[data-example]", { required: true });
      await safeClick(page, "[data-run]", { required: true });
      await soft("inv-wait", () => page.waitForSelector("#inv-aes:not(:empty)", { timeout: 20000 }), { required: true });
      await shot(page, name("invreq", "after-gen"));

      // AES encrypt / 成功解密（官方範例切解密模式）
      await page.goto(BASE + "/tools/ecpay-invoice-aes/", { waitUntil: "networkidle" });
      await safeClick(page, "[data-example]", { required: true });
      await safeClick(page, "[data-run]", { required: true });
      await page.waitForTimeout(500);
      await shot(page, name("aes", "after-run"));
      await soft("aes-mode-dec", () => page.check("input[name=aes-mode][value=dec]"), { required: true });
      await page.waitForTimeout(150);
      await safeClick(page, "[data-example]", { required: true });
      await safeClick(page, "[data-run]", { required: true });
      await soft("aes-wait-dec", () => page.waitForSelector(".tk-verdict.is-ok, .tk-verdict.is-warn, [data-result]:not([hidden])", { timeout: 12000 }), { required: true });
      await shot(page, name("aes", "after-decrypt"));

      // Webhook + 長 payload（此工具無 data-example，改填示範 payload）
      await page.goto(BASE + "/tools/webhook-inspector/", { waitUntil: "networkidle" });
      const sampleWh = "RtnCode=1&MerchantTradeNo=P5CSHOT001&MerchantID=2000132&TradeAmt=100&CheckMacValue=DEADBEEF";
      await soft("webhook-sample-fill", () => page.locator("textarea").first().fill(sampleWh), { required: true });
      await safeClick(page, "[data-run]", { required: true });
      await page.waitForTimeout(400);
      await shot(page, name("webhook", "after-parse"));
      const longWh = "RtnCode=1&MerchantTradeNo=LONG_" + "X".repeat(400) + "&CheckMacValue=ABC&Custom=" + encodeURIComponent("測".repeat(80));
      await soft("webhook-long-fill", () => page.locator("textarea").first().fill(longWh), { required: true });
      await safeClick(page, "[data-run]", { required: true });
      await page.waitForTimeout(400);
      await shot(page, name("webhook", "long-payload"));

      // 長 JSON
      await page.goto(BASE + "/tools/json-formatter/", { waitUntil: "networkidle" });
      const longJson = JSON.stringify({
        marker: "P5C_SHOT_LONG",
        pad: "Z".repeat(1200),
        rows: Array.from({ length: 40 }, (_, i) => ({ i, v: "val-" + i })),
      });
      await soft("json-long-fill", () => page.fill("#jf-in", longJson), { required: true });
      await safeClick(page, "[data-run]", { required: true });
      await page.waitForTimeout(400);
      await shot(page, name("jsonfmt", "long-input"));

      await ctx.close();
    }
  }

  // 首頁修改前：對 5b703a8 worktree 預覽拍攝（BASE_BEFORE）
  const beforeBase = (process.env.BASE_BEFORE || "http://127.0.0.1:8821").replace(/\/$/, "");
  let homeBeforeNote = "skipped";
  try {
    const bctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, colorScheme: "light" });
    const bp = await bctx.newPage();
    const res = await bp.goto(beforeBase + "/", { waitUntil: "networkidle", timeout: 20000 });
    if (res && res.ok()) {
      await shot(bp, metaName(["home", "before", "mobile390", "light", "dsf1"]));
      homeBeforeNote = "captured from BASE_BEFORE=" + beforeBase;
    } else {
      homeBeforeNote = "BASE_BEFORE returned " + (res && res.status());
    }
    await bctx.close();
  } catch (e) {
    homeBeforeNote = "failed: " + String(e.message || e).slice(0, 160);
  }

  const all = fs.readdirSync(OUT).filter((f) => f.endsWith(".png"));
  let worktreeClean = null;
  let scriptVersion = null;
  try {
    worktreeClean = execSync("git status --porcelain", { encoding: "utf8" }).trim() === "";
  } catch (_) { worktreeClean = null; }
  try {
    scriptVersion = execSync("git hash-object qa/p5cshot.js", { encoding: "utf8" }).trim();
  } catch (_) { scriptVersion = null; }
  const requiredFails = softNotes.filter((n) => n.required);
  fs.writeFileSync(
    path.join(OUT, "manifest.json"),
    JSON.stringify({
      base: BASE,
      base_before: beforeBase,
      commit_sha: commitSha,
      script: "qa/p5cshot.js",
      script_version: scriptVersion,
      worktree_clean: worktreeClean,
      script_note: "final: required-ops fail hard; optional soft-logged; same-code multi-product; clear states",
      created_at: new Date().toISOString(),
      home_before: homeBeforeNote,
      soft_notes: softNotes,
      required_fail_count: requiredFails.length,
      viewports: vps,
      themes,
      files: all,
      count: all.length,
    }, null, 2)
  );
  await browser.close();
  console.log("DONE", OUT, "count=", all.length, "sha=", commitSha, "softNotes=", softNotes.length);
  if (requiredFails.length) process.exit(2);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
