/**
 * Phase 5B 瀏覽器驗收：四個新工具功能、隱私／網路監控、XSS、回歸既有工具。
 * 用法：BASE=http://127.0.0.1:8796 CHROME="C:\\...\\chrome.exe" OUT=... node qa/p5bqa.js
 * 實機 Safari／Firefox：環境不支援時標 NOT_TESTED，不偽造 PASS。
 */
const { chromium, firefox, webkit } = require("playwright-core");
const fs = require("fs");
const path = require("path");

const BASE = process.env.BASE || "http://127.0.0.1:8796";
const OUT = process.env.OUT || process.env.P5BQA_OUT || path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "qa-json", "p5bqa.json");
const CHROME = process.env.CHROME || process.env.EDGE ||
  (process.platform === "win32"
    ? "C:\\\\Program Files (x86)\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe"
    : "/usr/bin/google-chrome");

const results = [];
const R = (name, ok, detail) => {
  const s = ok === "NOT_TESTED" ? "NOT_TESTED" : ok ? "PASS" : "FAIL";
  results.push({ name, status: s, detail: detail || "" });
  console.log(s, name, detail || "");
};

const NP_KEY = "12345678901234567890123456789012";
const NP_IV = "1234567890123456";
const NP_TRADEINFO = "ff91c8aa01379e4de621a44e5f11f72e4d25bdb1a18242db6cef9ef07d80b0165e476fd1d9acaa53170272c82d122961e1a0700a7427cfa1cf90db7f6d6593bbc93102a4d4b9b66d9974c13c31a7ab4bba1d4e0790f0cbbbd7ad64c6d3c8012a601ceaa808bff70f94a8efa5a4f984b9d41304ffd879612177c622f75f4214fa";
const NP_TRADESHA = "EA0A6CC37F40C1EA5692E7CBB8AE097653DF3E91365E6A9CD7E91312413C7BB8";
const AES_KEY = "ejCk326UnaZWKisg";
const AES_IV = "q9jcZX8Ib9LM8wYk";
const MARKER = "P5B_UNIQUE_" + Date.now();

function launchOpts() {
  const opts = { args: ["--no-sandbox"] };
  const chromePath = CHROME.replace(/\\\\/g, "\\");
  if (fs.existsSync(chromePath)) opts.executablePath = chromePath;
  else if (process.platform === "win32" && fs.existsSync("C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe"))
    opts.executablePath = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
  return opts;
}

async function attachMonitors(pg) {
  const net = [];
  pg.on("request", (req) => {
    net.push({ url: req.url(), method: req.method(), post: req.postData() || "", type: req.resourceType() });
  });
  await pg.addInitScript(() => {
    const wrap = (obj, name) => {
      if (!obj) return;
      ["setItem", "getItem", "removeItem", "clear"].forEach((m) => {
        const orig = obj[m] && obj[m].bind(obj);
        if (!orig) return;
        obj[m] = function () {
          window.__p5bStore = window.__p5bStore || [];
          window.__p5bStore.push({ store: name, m, args: Array.from(arguments).map(String) });
          return orig.apply(null, arguments);
        };
      });
    };
    try { wrap(window.localStorage, "localStorage"); } catch (e) {}
    try { wrap(window.sessionStorage, "sessionStorage"); } catch (e) {}
  });
  return { net };
}

function sensitiveLeak(net, markers) {
  const leaks = [];
  for (const r of net) {
    const blob = (r.url + " " + (r.post || "")).toLowerCase();
    for (const m of markers) {
      if (m && blob.includes(String(m).toLowerCase())) leaks.push({ m, url: r.url, method: r.method });
    }
  }
  return leaks;
}

function postComputeNet(net, afterTs) {
  return net.filter((r) => {
    if (r.url.startsWith(BASE) && (r.type === "document" || r.type === "stylesheet" || r.type === "script" || r.type === "image" || r.type === "font")) return false;
    return true;
  });
}

async function main() {
  let browser;
  try {
    browser = await chromium.launch(launchOpts());
  } catch (e) {
    R("chromium.launch", false, String(e.message || e));
    fs.writeFileSync(OUT, JSON.stringify({ results, base: BASE }, null, 2));
    process.exit(1);
  }

  const ctx = await browser.newContext();
  const pg = await ctx.newPage();
  const { net } = await attachMonitors(pg);

  // --- Tools hub ---
  await pg.goto(BASE + "/tools/", { waitUntil: "networkidle" });
  const hubText = await pg.locator("body").innerText();
  R("hub has six tools", /TradeInfo/.test(hubText) && /TradeSha/.test(hubText) && /Webhook/.test(hubText) && /封包/.test(hubText) && /CheckMacValue/.test(hubText) && /AES/.test(hubText), hubText.slice(0, 200));
  R("hub no Coming Soon", !/Coming Soon|即將推出|敬請期待/.test(hubText));
  const search = pg.locator("[data-tool-search]");
  if (await search.count()) {
    await search.fill("TradeSha");
    await pg.waitForTimeout(200);
    const visible = await pg.locator("[data-tool-card]:visible").count();
    R("hub search filters", visible >= 1 && visible <= 3, "visible=" + visible);
  } else {
    R("hub search filters", false, "missing data-tool-search");
  }

  // --- TradeInfo ---
  net.length = 0;
  await pg.goto(BASE + "/tools/newebpay-tradeinfo/", { waitUntil: "networkidle" });
  R("tradeinfo title", /TradeInfo/.test(await pg.title()));
  await pg.click("[data-example]");
  await pg.click("[data-run]");
  await pg.waitForTimeout(400);
  const tiOut = await pg.locator("output, [data-result]").first().innerText().catch(() => "");
  const bodyTi = await pg.locator("body").innerText();
  R("tradeinfo official encrypt", bodyTi.includes(NP_TRADEINFO.slice(0, 32)) || tiOut.includes(NP_TRADEINFO.slice(0, 32)), bodyTi.slice(0, 120));
  const leaksTi = sensitiveLeak(net, [NP_KEY, NP_IV, MARKER]);
  R("tradeinfo no sensitive net after compute", leaksTi.length === 0 && postComputeNet(net).filter((r) => !r.url.startsWith(BASE)).length === 0, JSON.stringify(leaksTi));

  // decrypt mode
  const modeDec = pg.locator("input[name=ti-mode][value=dec], input[name=tradeinfo-mode][value=dec], input[value=dec]");
  if (await modeDec.count()) {
    await modeDec.first().check();
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForTimeout(400);
    const decBody = await pg.locator("body").innerText();
    R("tradeinfo official decrypt", /UnitTest|3430112/.test(decBody));
  } else {
    R("tradeinfo official decrypt", false, "decrypt mode control not found");
  }

  // --- TradeSha ---
  net.length = 0;
  await pg.goto(BASE + "/tools/newebpay-tradesha/", { waitUntil: "networkidle" });
  await pg.click("[data-example]");
  await pg.click("[data-run]");
  await pg.waitForTimeout(400);
  const shaBody = await pg.locator("body").innerText();
  R("tradesha official", shaBody.includes(NP_TRADESHA));
  R("tradesha disclaimer", /不代表付款成功|付款成功/.test(shaBody));

  // --- Invoice request ---
  net.length = 0;
  await pg.goto(BASE + "/tools/ecpay-invoice-request/", { waitUntil: "networkidle" });
  R("invreq no send button", (await pg.locator("button:has-text('送出'), button:has-text('發送'), button:has-text('呼叫 API')").count()) === 0);
  if (await pg.locator("[data-example]").count()) {
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForTimeout(500);
  }
  const invBody = await pg.locator("body").innerText();
  R("invreq shows endpoint", /einvoice-stage\.ecpay\.com\.tw|einvoice\.ecpay\.com\.tw/.test(invBody));
  const invExtra = postComputeNet(net).filter((r) => /ecpay\.com\.tw/i.test(r.url));
  R("invreq no API call", invExtra.length === 0, JSON.stringify(invExtra.slice(0, 3)));

  // --- Webhook ---
  await pg.goto(BASE + "/tools/webhook-inspector/", { waitUntil: "networkidle" });
  const xss = '<img src=x onerror=window.__xss=1><script>window.__xss=1</script>RtnCode=1&CheckMacValue=DEAD';
  const ta = pg.locator("textarea").first();
  await ta.fill(xss);
  if (await pg.locator("[data-run]").count()) await pg.click("[data-run]");
  else if (await pg.locator("button:has-text('解析')").count()) await pg.click("button:has-text('解析')");
  await pg.waitForTimeout(300);
  const xssFlag = await pg.evaluate(() => window.__xss === 1);
  R("webhook XSS not executed", !xssFlag);
  const whBody = await pg.locator("body").innerText();
  R("webhook shows raw or parsed safely", /RtnCode|CheckMacValue|尚未驗證/.test(whBody));
  R("webhook unverified without keys", /尚未驗證/.test(whBody) || !(await pg.locator(".is-ok:has-text('一致')").count()));

  // storage check
  const storeHits = await pg.evaluate(() => (window.__p5bStore || []).filter((x) => {
    const blob = (x.args || []).join(" ").toLowerCase();
    return blob.includes("12345678901234567890123456789012") || blob.includes("ejck326");
  }));
  R("no sensitive storage writes", storeHits.length === 0, JSON.stringify(storeHits.slice(0, 3)));

  // BFCache wipe: fill then pageshow persisted simulation via wipe export
  await pg.goto(BASE + "/tools/newebpay-tradeinfo/", { waitUntil: "networkidle" });
  await pg.click("[data-example]");
  await pg.evaluate(() => { if (window.ToolUI && window.ToolUI.wipe) window.ToolUI.wipe(); });
  const keyVal = await pg.locator("input[type=password], input[data-sensitive-input]").first().inputValue().catch(() => "x");
  R("BFCache/wipe clears inputs", !keyVal || keyVal === "");

  // Viewports smoke
  for (const w of [1920, 1280, 768, 390, 320]) {
    await pg.setViewportSize({ width: w, height: 800 });
    await pg.goto(BASE + "/tools/newebpay-tradeinfo/", { waitUntil: "domcontentloaded" });
    const overflow = await pg.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 2);
    R("responsive tradeinfo @" + w, !overflow, overflow ? "horizontal overflow" : "ok");
  }

  // Firefox / WebKit optional
  for (const [name, eng] of [["firefox", firefox], ["webkit", webkit]]) {
    try {
      const b = await eng.launch({ args: ["--no-sandbox"] });
      const p = await b.newPage();
      await p.goto(BASE + "/tools/newebpay-tradesha/", { waitUntil: "domcontentloaded", timeout: 15000 });
      R(name + " tradesha loads", /TradeSha|藍新/.test(await p.title()) || /TradeSha|藍新/.test(await p.locator("h1").innerText()));
      await b.close();
    } catch (e) {
      R(name + " tradesha loads", "NOT_TESTED", String(e.message || e).slice(0, 120));
    }
  }

  await browser.close();

  const fail = results.filter((x) => x.status === "FAIL").length;
  const out = { base: BASE, fail, results, generatedAt: new Date().toISOString() };
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify(out, null, 2));
  console.log("Wrote", OUT, "FAIL=" + fail);
  process.exit(fail ? 1 : 0);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
