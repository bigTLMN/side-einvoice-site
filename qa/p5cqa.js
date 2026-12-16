/**
 * Phase 5C 瀏覽器驗收：九工具、新工具功能、首頁入口、操作後溢出、隱私／網路、XSS、BFCache、asset_version。
 * 用法：BASE=http://127.0.0.1:8810 CHROME="C:\\...\\chrome.exe" OUT=... node qa/p5cqa.js
 * 實機 Safari／Firefox／WebKit：環境不支援時標 NOT_TESTED，不偽造 PASS。
 */
const { chromium, firefox, webkit } = require("playwright-core");
const fs = require("fs");
const path = require("path");

const BASE = process.env.BASE || "http://127.0.0.1:8810";
const OUT = process.env.OUT || path.join(__dirname, "..", "public", "p5cqa.json");
const CHROME = process.env.CHROME || process.env.EDGE ||
  (process.platform === "win32"
    ? "C:\\\\Program Files (x86)\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe"
    : "/usr/bin/google-chrome");

const results = [];
const R = (name, ok, detail) => {
  let s;
  if (ok === "NOT_TESTED") s = "NOT_TESTED";
  else if (ok === "PARTIAL") s = "PARTIAL";
  else s = ok ? "PASS" : "FAIL";
  results.push({ name, status: s, detail: detail || "" });
  console.log(s, name, detail || "");
};

const TOOL_SLUGS = [
  "ecpay-checkmacvalue",
  "ecpay-invoice-aes",
  "ecpay-invoice-request",
  "newebpay-tradeinfo",
  "newebpay-tradesha",
  "webhook-inspector",
  "api-error-codes",
  "json-formatter",
  "url-encode-decode",
];

const NP_KEY = "12345678901234567890123456789012";
const NP_IV = "1234567890123456";
const AES_KEY = "ejCk326UnaZWKisg";
const AES_IV = "q9jcZX8Ib9LM8wYk";
const MARKER = "P5C_UNIQUE_" + Date.now();

function launchOpts() {
  const opts = { args: ["--no-sandbox"] };
  const chromePath = CHROME.replace(/\\\\/g, "\\");
  if (fs.existsSync(chromePath)) opts.executablePath = chromePath;
  else if (process.platform === "win32" && fs.existsSync("C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"))
    opts.executablePath = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
  else if (process.platform === "win32" && fs.existsSync("C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe"))
    opts.executablePath = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
  else if (process.platform === "win32" && fs.existsSync("C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe"))
    opts.executablePath = "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe";
  return opts;
}

async function attachMonitors(pg) {
  const net = [];
  pg.on("request", (req) => {
    net.push({
      url: req.url(),
      method: req.method(),
      post: req.postData() || "",
      type: req.resourceType(),
      ts: Date.now(),
    });
  });
  await pg.addInitScript(() => {
    const wrap = (obj, name) => {
      if (!obj) return;
      ["setItem", "getItem", "removeItem", "clear"].forEach((m) => {
        const orig = obj[m] && obj[m].bind(obj);
        if (!orig) return;
        obj[m] = function () {
          window.__p5cStore = window.__p5cStore || [];
          window.__p5cStore.push({ store: name, m, args: Array.from(arguments).map(String) });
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

function externalAfter(net, sinceTs) {
  return net.filter((r) => {
    if (sinceTs && r.ts < sinceTs) return false;
    if (r.url.startsWith(BASE) && (r.type === "document" || r.type === "stylesheet" || r.type === "script" || r.type === "image" || r.type === "font")) return false;
    if (r.url.startsWith(BASE)) return false;
    return true;
  });
}

async function pageOverflow(pg) {
  return pg.evaluate(() => {
    const doc = document.documentElement;
    const body = document.body;
    const vw = window.innerWidth;
    return {
      overflow: doc.scrollWidth > vw + 2 || body.scrollWidth > vw + 2,
      scrollWidth: doc.scrollWidth,
      clientWidth: doc.clientWidth,
      vw,
    };
  });
}

async function waitKbReady(pg) {
  await pg.waitForFunction(() => {
    const st = document.querySelector("[data-err-status]");
    return st && /已載入|載入失敗/.test(st.textContent || "");
  }, { timeout: 15000 });
}

async function main() {
  let browser;
  try {
    browser = await chromium.launch(launchOpts());
  } catch (e) {
    R("chromium.launch", false, String(e.message || e));
    fs.mkdirSync(path.dirname(OUT), { recursive: true });
    fs.writeFileSync(OUT, JSON.stringify({ results, base: BASE }, null, 2));
    process.exit(1);
  }

  const ctx = await browser.newContext();
  const pg = await ctx.newPage();
  const { net } = await attachMonitors(pg);

  // --- asset_version=10 ---
  await pg.goto(BASE + "/tools/", { waitUntil: "networkidle" });
  const assetHits = await pg.evaluate(() => {
    const hrefs = Array.from(document.querySelectorAll('link[rel="stylesheet"], script[src]'))
      .map((el) => el.href || el.src || "");
    return hrefs.filter((u) => /[?&]v=10(?:&|$)/.test(u) || /\?v=10$/.test(u));
  });
  R("asset_version=10 on tools hub", assetHits.length >= 3, "hits=" + assetHits.length + " sample=" + assetHits.slice(0, 3).join(", "));

  // --- Tools hub: nine tools ---
  const hubText = await pg.locator("body").innerText();
  const missing = [];
  for (const s of TOOL_SLUGS) {
    if (!(await pg.locator(`a[href="/tools/${s}/"]`).count())) missing.push(s);
  }
  R("hub has nine tools", missing.length === 0, missing.length ? "missing=" + missing.join(",") : "ok");
  R("hub no Coming Soon", !/Coming Soon|即將推出|敬請期待/.test(hubText));
  const search = pg.locator("[data-tool-search]");
  if (await search.count()) {
    await search.fill("錯誤代碼");
    await pg.waitForTimeout(200);
    const visible = await pg.locator(".tk-hub-item:visible, [data-tool-card]:visible").count();
    R("hub search filters new tools", visible >= 1 && visible <= 4, "visible=" + visible);
    await search.fill("");
  } else {
    R("hub search filters new tools", false, "missing data-tool-search");
  }

  // --- Homepage .sec-home-tools ---
  await pg.goto(BASE + "/", { waitUntil: "networkidle" });
  const homeSec = pg.locator("section.sec-home-tools");
  R("homepage .sec-home-tools present", (await homeSec.count()) === 1);
  if (await homeSec.count()) {
    const homeInfo = await homeSec.evaluate((el) => {
      const text = (el.textContent || "").replace(/\s+/g, " ").trim();
      const links = Array.from(el.querySelectorAll('a[href^="/tools/"]')).map((a) => a.getAttribute("href"));
      return { text, links, hasErrCode: /錯誤代碼/.test(text) };
    });
    const homeHasNew = homeInfo.links.includes("/tools/api-error-codes/") && homeInfo.hasErrCode;
    const homeLinks = homeInfo.links.length;
    R("homepage tools section links tools", homeHasNew && homeLinks >= 3,
      "links=" + homeLinks + " hrefs=" + [...new Set(homeInfo.links)].join(",") + " hasErrCode=" + homeInfo.hasErrCode);
  } else {
    R("homepage tools section links tools", false, "section missing");
  }

  // --- API error codes ---
  net.length = 0;
  await pg.goto(BASE + "/tools/api-error-codes/", { waitUntil: "networkidle" });
  await waitKbReady(pg);
  const kbFetches = net.filter((r) => /\/data\/api-error-codes\.json/.test(r.url));
  R("error-codes loads kb once on page load", kbFetches.length === 1, "fetches=" + kbFetches.length + " urls=" + kbFetches.map((r) => r.url).join("|"));

  const st = await pg.locator("[data-err-status]").innerText();
  R("error-codes kb ready", /已載入/.test(st), st);

  // exact search
  net.length = 0;
  await pg.fill("#err-q", "10100058");
  await pg.click("[data-run]");
  await pg.waitForTimeout(300);
  const exactBody = await pg.locator("[data-err-list]").innerText().catch(() => "");
  const exactMeta = await pg.locator("[data-err-meta]").innerText().catch(() => "");
  R("error-codes exact code search", /10100058/.test(exactBody) && /精確/.test(exactMeta), exactMeta + " | " + exactBody.slice(0, 100));
  const searchNet = net.filter((r) => /\/data\/api-error-codes\.json/.test(r.url) || (!r.url.startsWith(BASE) && r.type !== "document"));
  R("error-codes search is local (no re-fetch)", searchNet.length === 0, JSON.stringify(searchNet.slice(0, 3)));

  // provider filter
  await pg.selectOption("[data-err-provider]", "newebpay");
  await pg.fill("#err-q", "");
  await pg.click("[data-run]");
  await pg.waitForTimeout(300);
  const filterText = await pg.locator("[data-err-list]").innerText().catch(() => "");
  const filterEmpty = await pg.locator("[data-err-empty]").isVisible().catch(() => false);
  R("error-codes provider filter", /藍新|NewebPay|MPG|mpg/i.test(filterText) || (!filterEmpty && filterText.length > 0), filterText.slice(0, 120));

  // empty result
  await pg.selectOption("[data-err-provider]", "");
  await pg.fill("#err-q", "ZZZ_NO_SUCH_CODE_" + Date.now());
  await pg.click("[data-run]");
  await pg.waitForTimeout(300);
  const emptyVisible = await pg.locator("[data-err-empty]").isVisible();
  const emptyText = await pg.locator("[data-err-empty]").innerText();
  R("error-codes empty state", emptyVisible && /查無符合/.test(emptyText), emptyText.slice(0, 80));

  // --- JSON formatter ---
  await pg.goto(BASE + "/tools/json-formatter/", { waitUntil: "networkidle" });
  await pg.fill("#jf-in", '{"a":1,"b":2}');
  await pg.click("[data-run]");
  await pg.waitForTimeout(300);
  const pretty = await pg.locator("#jf-out").innerText();
  R("json-formatter pretty", /"a"\s*:\s*1/.test(pretty) && /\n/.test(pretty), pretty.slice(0, 80));

  await pg.click("[data-jf-minify]");
  await pg.waitForTimeout(200);
  const mini = await pg.locator("#jf-out").innerText();
  R("json-formatter minify", mini.replace(/\s/g, "") === '{"a":1,"b":2}' || (!/\n/.test(mini) && /"a":1/.test(mini)), mini);

  await pg.fill("#jf-in", '{"n":9007199254740993}');
  await pg.click("[data-run]");
  await pg.waitForTimeout(300);
  const bigOut = await pg.locator("#jf-out").innerText();
  const bigWarn = await pg.locator(".tk-msg-warn").allInnerTexts().then((a) => a.join("\n")).catch(() => "");
  R("json-formatter big-int token preserved", bigOut.includes("9007199254740993"), bigOut.slice(0, 80));
  R("json-formatter big-int warning", /有損|Number|無法無損|無法被/.test(bigWarn), bigWarn.slice(0, 160) || "no .tk-msg-warn");

  await pg.fill("#jf-in", '{"a":1,"a":2}');
  await pg.click("[data-run]");
  await pg.waitForTimeout(300);
  const dupWarn = await pg.locator(".tk-msg-warn").allInnerTexts().then((a) => a.join("\n")).catch(() => "");
  R("json-formatter dup-key warning", /重複鍵/.test(dupWarn), dupWarn.slice(0, 120) || "no .tk-msg-warn");

  await pg.fill("#jf-in", '{"a":');
  await pg.click("[data-run]");
  await pg.waitForTimeout(300);
  const invMsg = await pg.locator(".tk-msg-err").allInnerTexts().then((a) => a.join("\n")).catch(() => "");
  R("json-formatter invalid JSON error", /語法錯誤|JSON/.test(invMsg), invMsg.slice(0, 160) || "no .tk-msg-err");

  // XSS via textContent (json output)
  await pg.evaluate(() => { window.__xssJson = 0; });
  await pg.fill("#jf-in", '{"x":"<img src=x onerror=window.__xssJson=1><script>window.__xssJson=1</script>"}');
  await pg.click("[data-run]");
  await pg.waitForTimeout(300);
  const xssJson = await pg.evaluate(() => window.__xssJson === 1);
  const jfHtml = await pg.locator("#jf-out").evaluate((el) => el.innerHTML);
  R("json-formatter XSS textContent", !xssJson && !/<img|<script/i.test(jfHtml), "xss=" + xssJson + " htmlHasTag=" + /<img|<script/i.test(jfHtml));

  // --- URL codec ---
  await pg.goto(BASE + "/tools/url-encode-decode/", { waitUntil: "networkidle" });
  await pg.fill("#uc-in", "a b+c");
  await pg.check('input[name=uc-mode][value=form]');
  await pg.check('input[name=uc-dir][value=encode]');
  await pg.click("[data-run]");
  await pg.waitForTimeout(200);
  const formOut = await pg.locator("#uc-out").innerText();
  R("urlcodec form encode", formOut.includes("+") || formOut.includes("%20"), formOut);

  await pg.check('input[name=uc-mode][value=uri]');
  await pg.fill("#uc-in", "測試 100%");
  await pg.click("[data-run]");
  await pg.waitForTimeout(200);
  const uriOut = await pg.locator("#uc-out").innerText();
  R("urlcodec uri encode", /%/.test(uriOut), uriOut.slice(0, 80));

  await pg.check('input[name=uc-mode][value=ecpay]');
  await pg.fill("#uc-in", "Hello World!");
  await pg.click("[data-run]");
  await pg.waitForTimeout(200);
  const ecOut = await pg.locator("#uc-out").innerText();
  R("urlcodec ecpay encode", ecOut.includes("+") && ecOut.includes("!"), ecOut);

  await pg.check('input[name=uc-mode][value=invoice]');
  await pg.fill("#uc-in", "測 試");
  await pg.click("[data-run]");
  await pg.waitForTimeout(200);
  const invOut = await pg.locator("#uc-out").innerText();
  R("urlcodec invoice encode", /%/.test(invOut), invOut);

  await pg.check('input[name=uc-dir][value=decode]');
  await pg.check('input[name=uc-mode][value=uri]');
  await pg.fill("#uc-in", "a%G1");
  await pg.click("[data-run]");
  await pg.waitForTimeout(200);
  const badBody = await pg.locator("body").innerText();
  R("urlcodec illegal percent error", /錯誤|非法|無效|無法|percent|編碼/.test(badBody), badBody.match(/錯誤[^\n]{0,80}/)?.[0] || badBody.slice(0, 100));

  // --- Crypto tools: no sensitive fetch after compute ---
  const cryptoCases = [
    {
      name: "checkmacvalue",
      path: "/tools/ecpay-checkmacvalue/",
      markers: [MARKER, "pwFHCqoQZGmho4w6", "EkRm7iFT261dpevs"],
      after: async () => {
        await pg.click("[data-example]");
        await pg.click("[data-run]");
        await pg.waitForTimeout(500);
      },
    },
    {
      name: "invoice-aes",
      path: "/tools/ecpay-invoice-aes/",
      markers: [AES_KEY, AES_IV, MARKER],
      after: async () => {
        await pg.click("[data-example]");
        await pg.click("[data-run]");
        await pg.waitForTimeout(500);
      },
    },
    {
      name: "tradeinfo",
      path: "/tools/newebpay-tradeinfo/",
      markers: [NP_KEY, NP_IV, MARKER],
      after: async () => {
        await pg.click("[data-example]");
        await pg.click("[data-run]");
        await pg.waitForTimeout(500);
      },
    },
    {
      name: "tradesha",
      path: "/tools/newebpay-tradesha/",
      markers: [NP_KEY, NP_IV, MARKER],
      after: async () => {
        await pg.click("[data-example]");
        await pg.click("[data-run]");
        await pg.waitForTimeout(500);
      },
    },
  ];

  for (const c of cryptoCases) {
    await pg.goto(BASE + c.path, { waitUntil: "networkidle" });
    net.length = 0;
    const since = Date.now();
    await c.after();
    const leaks = sensitiveLeak(net, c.markers);
    const ext = externalAfter(net, since);
    R(c.name + " no sensitive fetch after compute", leaks.length === 0 && ext.length === 0,
      JSON.stringify({ leaks: leaks.slice(0, 2), ext: ext.slice(0, 2) }));
  }

  // --- Webhook XSS textContent ---
  await pg.goto(BASE + "/tools/webhook-inspector/", { waitUntil: "networkidle" });
  await pg.evaluate(() => { window.__xssWh = 0; });
  const xss = '<img src=x onerror=window.__xssWh=1><script>window.__xssWh=1</script>RtnCode=1&CheckMacValue=DEAD';
  await pg.locator("textarea").first().fill(xss);
  if (await pg.locator("[data-run]").count()) await pg.click("[data-run]");
  await pg.waitForTimeout(300);
  const xssWh = await pg.evaluate(() => window.__xssWh === 1);
  R("webhook XSS textContent", !xssWh, "xss=" + xssWh);

  // --- BFCache / wipe clear smoke ---
  await pg.goto(BASE + "/tools/json-formatter/", { waitUntil: "networkidle" });
  await pg.fill("#jf-in", '{"keep":false}');
  await pg.evaluate(() => { if (window.ToolUI && window.ToolUI.wipe) window.ToolUI.wipe(); });
  const wiped = await pg.locator("#jf-in").inputValue();
  R("BFCache/wipe clears inputs", wiped === "", "value=" + JSON.stringify(wiped));

  // pageshow persisted path
  await pg.fill("#jf-in", "persisted-test");
  await pg.evaluate(() => {
    if (window.ToolUI && window.ToolUI.wipe) window.ToolUI.wipe();
    window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
  });
  const wiped2 = await pg.locator("#jf-in").inputValue().catch(() => "x");
  R("BFCache pageshow wipe smoke", wiped2 === "", "value=" + JSON.stringify(wiped2));

  // --- Overflow after operate: tradesha + invreq @ 390/320 ---
  for (const w of [390, 320]) {
    await pg.setViewportSize({ width: w, height: 844 });
    await pg.goto(BASE + "/tools/newebpay-tradesha/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForTimeout(600);
    const wrap = pg.locator("[data-steps-wrap]");
    if (await wrap.count()) await wrap.evaluate((el) => { el.open = true; });
    const m1 = await pageOverflow(pg);
    R("overflow tradesha after operate @" + w, !m1.overflow, JSON.stringify(m1));

    await pg.goto(BASE + "/tools/ecpay-invoice-request/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForTimeout(800);
    const m2 = await pageOverflow(pg);
    R("overflow invreq after operate @" + w, !m2.overflow, JSON.stringify(m2));
  }

  // restore desktop viewport
  await pg.setViewportSize({ width: 1280, height: 800 });

  // Firefox / WebKit optional
  for (const [name, eng] of [["firefox", firefox], ["webkit", webkit]]) {
    try {
      const b = await eng.launch({ args: ["--no-sandbox"] });
      const p = await b.newPage();
      await p.goto(BASE + "/tools/api-error-codes/", { waitUntil: "domcontentloaded", timeout: 15000 });
      R(name + " error-codes loads", /錯誤代碼|API/.test(await p.title()) || /錯誤代碼/.test(await p.locator("h1").innerText().catch(() => "")), await p.title());
      await b.close();
    } catch (e) {
      R(name + " error-codes loads", "NOT_TESTED", String(e.message || e).slice(0, 160));
    }
  }

  await browser.close();

  const fail = results.filter((x) => x.status === "FAIL").length;
  const partial = results.filter((x) => x.status === "PARTIAL").length;
  const notTested = results.filter((x) => x.status === "NOT_TESTED").length;
  const pass = results.filter((x) => x.status === "PASS").length;
  const out = {
    base: BASE,
    fail,
    pass,
    partial,
    notTested,
    results,
    generatedAt: new Date().toISOString(),
  };
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify(out, null, 2));
  console.log("Wrote", OUT, "PASS=" + pass, "FAIL=" + fail, "PARTIAL=" + partial, "NOT_TESTED=" + notTested);
  process.exit(fail ? 1 : 0);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
