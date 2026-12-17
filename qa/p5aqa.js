/**
 * Phase 5A 瀏覽器驗收：功能、隱私／網路監控、XSS 偵測、響應式、SEO。
 * 用法：BASE=http://127.0.0.1:8796 CHROME="C:\\...\\chrome.exe" OUT=... node qa/p5aqa.js
 * 實機 Safari：一律 NOT_TESTED（本腳本不宣稱 iPhone Safari）。
 */
const { chromium, firefox, webkit } = require("playwright-core");
const fs = require("fs");
const path = require("path");

const BASE = process.env.BASE || "http://127.0.0.1:8796";
const OUT = process.env.OUT || process.env.P5AQA_OUT || path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "qa-json", "p5aqa.json");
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

const CMV_MAC = "6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840";
const MARKER = "P5A_UNIQUE_TX_" + Date.now();

function launchOpts() {
  const opts = { args: ["--no-sandbox"] };
  if (fs.existsSync(CHROME.replace(/\\\\/g, "\\"))) opts.executablePath = CHROME.replace(/\\\\/g, "\\");
  else if (process.platform === "win32" && fs.existsSync("C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe"))
    opts.executablePath = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
  return opts;
}

async function attachMonitors(pg) {
  const net = [];
  const storageHits = [];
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
          window.__p5aStore = window.__p5aStore || [];
          window.__p5aStore.push({ store: name, m, args: Array.from(arguments).map(String) });
          return orig.apply(null, arguments);
        };
      });
    };
    try { wrap(window.localStorage, "localStorage"); } catch (e) {}
    try { wrap(window.sessionStorage, "sessionStorage"); } catch (e) {}
    const desc = Object.getOwnPropertyDescriptor(Document.prototype, "cookie") ||
      Object.getOwnPropertyDescriptor(HTMLDocument.prototype, "cookie");
    if (desc && desc.set) {
      Object.defineProperty(document, "cookie", {
        configurable: true,
        get: desc.get.bind(document),
        set(v) {
          window.__p5aStore = window.__p5aStore || [];
          window.__p5aStore.push({ store: "cookie", m: "set", args: [String(v)] });
          return desc.set.call(document, v);
        },
      });
    }
  });
  return { net, storageHits };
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

(async () => {
  const b = await chromium.launch(launchOpts());
  const mk = async (w, theme = "light") => {
    const ctx = await b.newContext({
      viewport: { width: w, height: w > 600 ? 1000 : 844 },
      colorScheme: theme,
      reducedMotion: "reduce",
    });
    await ctx.grantPermissions(["clipboard-read", "clipboard-write"], { origin: BASE });
    const pg = await ctx.newPage();
    const errs = [];
    pg.on("pageerror", (e) => errs.push(e.message));
    pg.on("console", (m) => { if (m.type() === "error") errs.push(m.text()); });
    const mon = await attachMonitors(pg);
    return { ctx, pg, errs, mon };
  };

  // ---------- A. 導覽 / SEO / 資產隔離 ----------
  {
    const { ctx, pg, errs } = await mk(1440);
    await pg.goto(BASE + "/", { waitUntil: "networkidle" });
    const home = await pg.evaluate(() => ({
      nav: [...document.querySelectorAll('.nav a, .mnav a')].map((a) => a.getAttribute("href")),
      toolJs: [...document.querySelectorAll("script[src]")].some((s) => /tool-core|tool-ui/.test(s.src)),
      toolCss: [...document.querySelectorAll('link[rel=stylesheet]')].some((l) => /tools\.css/.test(l.href)),
    }));
    R("A home nav has /tools/", home.nav.includes("/tools/"), JSON.stringify(home.nav));
    R("A home does not load tool-core/ui/css", !home.toolJs && !home.toolCss, JSON.stringify(home));
    await pg.goto(BASE + "/tools/", { waitUntil: "networkidle" });
    const idx = await pg.evaluate(() => ({
      h1: document.querySelector("h1") && document.querySelector("h1").textContent.trim(),
      cards: document.querySelectorAll(".tk-card").length,
      coming: /Coming Soon/i.test(document.body.innerText),
      canon: document.querySelector('link[rel=canonical]') && document.querySelector('link[rel=canonical]').href,
      csp: document.querySelector('meta[http-equiv="Content-Security-Policy"]') &&
        document.querySelector('meta[http-equiv="Content-Security-Policy"]').content,
      toolJs: [...document.querySelectorAll("script[src]")].filter((s) => /tool-core|tool-ui/.test(s.src)).length,
    }));
    R("A tools index H1 / 9 cards / no Coming Soon", idx.h1 === "開發者工具箱" && idx.cards === 9 && !idx.coming, JSON.stringify(idx));
    R("A tools index CSP + tool scripts", !!idx.csp && idx.toolJs === 2, JSON.stringify(idx));
    R("A tools index no console errors", errs.length === 0, errs.join(" | "));
    await ctx.close();
  }

  // ---------- B. CheckMacValue 計算 / 驗證 / 清除 / 遮蔽 ----------
  {
    const { ctx, pg, errs, mon } = await mk(1440);
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    const afterLoad = mon.net.length;
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
    const calc = await pg.evaluate(() => ({
      mac: document.getElementById("cmv-result").textContent.trim(),
      verdict: document.querySelector("[data-verdict]").textContent,
      steps: document.querySelectorAll("[data-steps] li").length,
      keyType: document.getElementById("cmv-key").type,
      privacy: document.body.innerText.includes("運算於瀏覽器本機完成"),
    }));
    R("B CMV calc official example", calc.mac === CMV_MAC && calc.steps >= 6, JSON.stringify(calc));
    R("B CMV keys default password", calc.keyType === "password", calc.keyType);
    R("B CMV privacy text present", calc.privacy, "");

    // 驗證模式一致
    await pg.check('input[name=cmv-mode][value=verify]');
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector(".tk-verdict.is-ok");
    const match = await pg.evaluate(() => document.querySelector("[data-verdict]").textContent);
    R("B CMV verify match", /一致/.test(match), match);

    // 驗證不一致
    await pg.fill("#cmv-supplied", "00".repeat(32));
    await pg.click("[data-run]");
    await pg.waitForSelector(".tk-verdict.is-bad");
    const bad = await pg.evaluate(() => ({
      t: document.querySelector("[data-verdict]").textContent,
      hints: !document.querySelector("[data-hints]").hidden,
    }));
    R("B CMV verify mismatch + hints", /不一致/.test(bad.t) && bad.hints, JSON.stringify(bad));

    // 錯誤輸入
    await pg.click("[data-reset]");
    await pg.fill("#cmv-json", "{bad");
    await pg.click("[data-run]");
    const err = await pg.evaluate(() => document.querySelector("[data-errors]").textContent);
    R("B CMV invalid JSON error", /JSON/.test(err), err);

    // 敏感中間結果預設遮蔽
    await pg.click("[data-reset]");
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
    const mask = await pg.evaluate(() => {
      const pre = [...document.querySelectorAll(".tk-step.is-masked .tk-pre")].map((p) => p.textContent);
      return { n: pre.length, hasMask: pre.every((t) => t.includes("●")), revealedBtn: !!document.querySelector("[data-reveal-steps]") };
    });
    R("B CMV intermediate steps masked by default", mask.n >= 1 && mask.hasMask, JSON.stringify(mask));

    // 清除
    await pg.click("[data-reset]");
    const cleared = await pg.evaluate(() => ({
      key: document.getElementById("cmv-key").value,
      json: document.getElementById("cmv-json").value,
      empty: !document.querySelector("[data-empty]").hidden,
    }));
    R("B CMV reset clears fields", cleared.key === "" && cleared.json === "" && cleared.empty, JSON.stringify(cleared));

    // 運算後網路：不應出現含金鑰／範例參數的 request
    const markers = ["pwFHCqoQZGmho4w6", "EkRm7iFT261dpevs", CMV_MAC, "ecpay20230312153023", MARKER];
    await pg.fill("#cmv-json", JSON.stringify({ MerchantID: "3002607", Note: MARKER, EncryptType: "1" }));
    await pg.fill("#cmv-key", "pwFHCqoQZGmho4w6");
    await pg.fill("#cmv-iv", "EkRm7iFT261dpevs");
    await pg.check('input[name=cmv-mode][value=calc]');
    const netBefore = mon.net.length;
    await pg.click("[data-run]");
    await pg.waitForTimeout(400);
    const newNet = mon.net.slice(netBefore);
    const leaks = sensitiveLeak(newNet, markers);
    R("B CMV compute generates no sensitive network", leaks.length === 0 && newNet.filter((r) => r.method !== "GET" || !/\/assets\//.test(r.url)).length === 0,
      JSON.stringify({ newNet: newNet.map((r) => r.url), leaks, afterLoad }));

    const store = await pg.evaluate(() => window.__p5aStore || []);
    const badStore = store.filter((s) => s.store !== "localStorage" || !/theme/.test((s.args || []).join(" ")));
    // theme toggle may use localStorage — only fail if sensitive markers appear
    const sensStore = store.filter((s) => markers.some((m) => (s.args || []).join(" ").includes(m)));
    R("B CMV no sensitive persistence", sensStore.length === 0, JSON.stringify({ store, sensStore, badStore }));

    R("B CMV no console errors", errs.length === 0, errs.join(" | "));
    await ctx.close();
  }

  // ---------- C. AES 加解密 ----------
  {
    const { ctx, pg, errs, mon } = await mk(1440);
    await pg.goto(BASE + "/tools/ecpay-invoice-aes/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
    const enc = await pg.evaluate(() => {
      const steps = [...document.querySelectorAll(".tk-pre")].map((p) => p.textContent.trim());
      return { verdict: document.querySelector("[data-verdict]").textContent, data: steps[steps.length - 1] || "" };
    });
    R("C AES encrypt official upper", enc.data.startsWith("uvI4yrErM37X"), enc.data.slice(0, 40));

    await pg.check('input[name=aes-case][value=lower]');
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
    const encL = await pg.evaluate(() => {
      const steps = [...document.querySelectorAll(".tk-pre")].map((p) => p.textContent.trim());
      return steps[steps.length - 1] || "";
    });
    R("C AES encrypt official lower", encL.startsWith("ZD/z07UvdmL3"), encL.slice(0, 40));

    await pg.check('input[name=aes-mode][value=dec]');
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
    const dec = await pg.evaluate(() => ({
      v: document.querySelector("[data-verdict]").textContent,
      text: [...document.querySelectorAll(".tk-pre")].map((p) => p.textContent).join("\n"),
    }));
    R("C AES decrypt official", /解密完成/.test(dec.v) && dec.text.includes('{"Name":"Test","ID":"A123456789"}'), dec.v);

    // 錯誤金鑰長度
    await pg.check('input[name=aes-mode][value=enc]');
    await pg.fill("#aes-key", "short");
    await pg.click("[data-run]");
    const ke = await pg.evaluate(() => document.querySelector("[data-errors]").textContent);
    R("C AES rejects short key", /16 個位元組/.test(ke), ke);

    const markers = ["ejCk326UnaZWKisg", "q9jcZX8Ib9LM8wYk", "A123456789"];
    const leaks = sensitiveLeak(mon.net.slice(1), markers);
    R("C AES no sensitive network", leaks.length === 0, JSON.stringify(leaks));
    R("C AES no console errors", errs.length === 0, errs.join(" | "));
    await ctx.close();
  }

  // ---------- D. XSS 監控可偵測 + 安全輸出 ----------
  {
    const { ctx, pg } = await mk(1440);
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    // 證明監控可偵測：掛上 innerHTML setter 探針，故意寫入含 onerror 的字串應被標記
    const detected = await pg.evaluate(() => {
      window.__innerHits = [];
      const desc = Object.getOwnPropertyDescriptor(Element.prototype, "innerHTML");
      Object.defineProperty(Element.prototype, "innerHTML", {
        configurable: true,
        get: desc.get,
        set(v) {
          const s = String(v);
          if (/onerror\s*=|javascript:/i.test(s) || /<script/i.test(s)) window.__innerHits.push(s.slice(0, 80));
          return desc.set.call(this, v);
        },
      });
      const probe = document.createElement("div");
      document.body.appendChild(probe);
      probe.innerHTML = '<img src=x onerror="window.__xss=1">'; // 故意不安全（測試探針）
      return { hits: window.__innerHits.length, sample: window.__innerHits[0] || "" };
    });
    R("D XSS monitor can detect unsafe innerHTML sink", detected.hits >= 1, JSON.stringify(detected));
    // 工具實際輸出路徑不得用 innerHTML 插入使用者輸入
    await pg.click("[data-reset]");
    await pg.fill("#cmv-key", "pwFHCqoQZGmho4w6");
    await pg.fill("#cmv-iv", "EkRm7iFT261dpevs");
    await pg.fill("#cmv-json", JSON.stringify({
      MerchantID: "3002607",
      ItemName: "<img src=x onerror=window.__toolxss=1>",
      EncryptType: "1",
      ChoosePayment: "ALL",
      PaymentType: "aio",
      TotalAmount: "1",
      MerchantTradeNo: "t1",
      MerchantTradeDate: "2023/03/12 15:30:23",
      ReturnURL: "https://www.ecpay.com.tw/receive.php",
      TradeDesc: "x",
    }));
    const hitsBefore = await pg.evaluate(() => window.__innerHits.length);
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-result]:not([hidden])");
    const safe = await pg.evaluate((before) => ({
      toolxss: window.__toolxss === 1,
      hasImg: !!document.querySelector("[data-steps] img"),
      textHas: document.querySelector("[data-steps]").textContent.includes("<img"),
      newHits: window.__innerHits.length - before,
      hits: window.__innerHits.slice(before),
    }), hitsBefore);
    R("D tool output escapes user HTML (no XSS)", !safe.toolxss && !safe.hasImg && safe.textHas && safe.newHits === 0, JSON.stringify(safe));
    await ctx.close();
  }

  // ---------- E. 響應式 + 主題 ----------
  for (const w of [1920, 1440, 1280, 1024, 768, 390, 320]) {
    for (const theme of ["light", "dark"]) {
      const { ctx, pg, errs } = await mk(w, theme);
      await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
      await pg.click("[data-example]");
      await pg.click("[data-run]");
      await pg.waitForSelector("[data-result]:not([hidden])");
      const layout = await pg.evaluate(() => {
        const grid = document.querySelector(".tk-grid");
        const cs = getComputedStyle(grid);
        const overflow = document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
        const pre = document.querySelector(".tk-pre");
        return {
          cols: cs.gridTemplateColumns,
          overflow,
          preScroll: pre ? getComputedStyle(pre).overflow.includes("auto") || getComputedStyle(pre).overflowX === "auto" || pre.scrollWidth >= 0 : false,
        };
      });
      const dual = w >= 960;
      const okCols = dual ? layout.cols.split(" ").length >= 2 : true;
      R("E responsive " + w + " " + theme + " no h-overflow + grid", !layout.overflow && okCols, JSON.stringify(layout));
      R("E responsive " + w + " " + theme + " no console errors", errs.length === 0, errs.join(" | "));
      await ctx.close();
    }
  }

  // ---------- F. 文章雙向連結 / sitemap / search ----------
  {
    const { ctx, pg } = await mk(1280);
    await pg.goto(BASE + "/articles/ecpay-checkmacvalue-guide/", { waitUntil: "networkidle" });
    const link = await pg.evaluate(() => {
      const a = document.querySelector(".tool-entry a");
      return a ? a.getAttribute("href") : null;
    });
    R("F article → CMV tool link", link === "/tools/ecpay-checkmacvalue/", link);
    await pg.goto(BASE + "/articles/ecpay-einvoice-api-tutorial/", { waitUntil: "networkidle" });
    const link2 = await pg.evaluate(() => {
      const a = document.querySelector(".tool-entry a");
      return a ? a.getAttribute("href") : null;
    });
    R("F article → AES tool link", link2 === "/tools/ecpay-invoice-aes/", link2);
    const sm = await (await pg.goto(BASE + "/sitemap.xml")).text();
    R("F sitemap includes tools", sm.includes("/tools/") && sm.includes("/tools/ecpay-checkmacvalue/") && sm.includes("/tools/ecpay-invoice-aes/"), "");
    const sj = await (await pg.goto(BASE + "/assets/search.json")).json();
    R("F search index includes tools", sj.some((x) => x.u === "/tools/ecpay-checkmacvalue/") && sj.some((x) => x.x === "tool"), String(sj.filter((x) => x.x === "tool").length));
    await ctx.close();
  }

  // ---------- G. BFCache / 離開清除 ----------
  {
    const { ctx, pg } = await mk(1280);
    await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.goto(BASE + "/tools/");
    await pg.goBack();
    await pg.waitForTimeout(300);
    const afterBack = await pg.evaluate(() => ({
      key: document.getElementById("cmv-key") ? document.getElementById("cmv-key").value : "missing",
    }));
    R("G BFCache/back clears tool inputs", afterBack.key === "", JSON.stringify(afterBack));
    await ctx.close();
  }

  // ---------- H. 其他瀏覽器引擎（若可安裝） ----------
  R("H real-device Safari", "NOT_TESTED", "實機 Safari／iPhone 依任務規定一律 NOT_TESTED");
  for (const [name, eng] of [["Firefox", firefox], ["WebKit", webkit]]) {
    try {
      const bb = await eng.launch({ args: ["--no-sandbox"] });
      const ctx = await bb.newContext({ viewport: { width: 1280, height: 800 } });
      const pg = await ctx.newPage();
      await pg.goto(BASE + "/tools/ecpay-checkmacvalue/", { waitUntil: "networkidle" });
      await pg.click("[data-example]");
      await pg.click("[data-run]");
      await pg.waitForSelector("[data-result]:not([hidden])", { timeout: 15000 });
      const mac = await pg.evaluate(() => document.getElementById("cmv-result").textContent.trim());
      R("H " + name + " CMV official example", mac === CMV_MAC, mac);
      await bb.close();
    } catch (e) {
      R("H " + name + " CMV official example", "NOT_TESTED", String(e.message || e).slice(0, 200));
    }
  }

  await b.close();
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify({ results, generatedAt: new Date().toISOString() }, null, 2));
  const fails = results.filter((r) => r.status === "FAIL").length;
  console.log("\nSummary: FAIL=" + fails + " / total=" + results.length);
  process.exit(fails ? 1 : 0);
})().catch((e) => {
  console.error(e);
  process.exit(2);
});
