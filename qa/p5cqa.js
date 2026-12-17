/**
 * Phase 5C 瀏覽器驗收：九工具、新工具功能、首頁入口、操作後溢出、隱私／網路、XSS、BFCache、asset_version。
 * 用法：BASE=http://127.0.0.1:8810 CHROME="C:\\...\\chrome.exe" P5CQA_OUT=... node qa/p5cqa.js
 * 注意：結果檔請用 P5CQA_OUT（檔案路徑）。截圖腳本請用 P5CSHOT_OUT（資料夾）。
 * 兼容舊變數 OUT，但若 OUT 指向資料夾會立即報錯（避免 EISDIR）。
 * 實機 Safari／Firefox／WebKit：環境不支援時標 NOT_TESTED，不偽造 PASS。
 */
const { chromium, firefox, webkit } = require("playwright-core");
const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

const BASE = process.env.BASE || "http://127.0.0.1:8810";
function resolveOutFile() {
  const preferred = process.env.P5CQA_OUT;
  const legacy = process.env.OUT;
  const fallback = path.join(__dirname, "..", "public", "p5cqa.json");
  const candidate = preferred || legacy || fallback;
  try {
    if (fs.existsSync(candidate) && fs.statSync(candidate).isDirectory()) {
      console.error(
        "EISDIR: P5CQA_OUT/OUT 指向資料夾「" + candidate + "」。" +
        "p5cqa 需要 JSON 檔案路徑；若剛跑過 p5cshot，請改用 P5CSHOT_OUT 當截圖目錄，並以 P5CQA_OUT=<file.json> 指定結果檔。"
      );
      process.exit(1);
    }
  } catch (e) {
    if (e && e.code !== "ENOENT") throw e;
  }
  return candidate;
}
const OUT = resolveOutFile();
let HEAD_SHA = "unknown";
try { HEAD_SHA = execSync("git rev-parse HEAD", { encoding: "utf8" }).trim(); } catch (_) {}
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
  // Playwright 預設會關閉 bfcache（--disable-back-forward-cache）；拿掉它才有機會測到真實的 pageshow.persisted
  const opts = { args: ["--no-sandbox"], ignoreDefaultArgs: ["--disable-back-forward-cache"] };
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

/**
 * 瀏覽器端監控（由 addInitScript 注入，每個文件載入時重新安裝）。
 * 注意：不可用「localStorage.setItem = fn」這種實例覆寫——Storage 的具名屬性 setter 會把它存成一筆 "setItem" 資料。
 * 一律改包 Storage.prototype；直接屬性賦值（localStorage.foo = x）另由 collectState 的內容傾印抓出。
 */
function monitorInit() {
  const log = (window.__p5cMon = window.__p5cMon || []);
  window.__p5cStore = window.__p5cStore || [];
  window.__p5cPageshow = window.__p5cPageshow || [];
  window.__p5cOrig = window.__p5cOrig || {};
  const safe = (fn) => { try { fn(); } catch (e) { /* 監控本身不可影響受測頁面 */ } };
  safe(() => { window.addEventListener("pageshow", (e) => window.__p5cPageshow.push(!!e.persisted)); });
  safe(() => {
    const P = Storage.prototype;
    ["setItem", "removeItem", "clear"].forEach((m) => {
      const orig = P[m];
      P[m] = function () {
        let store = "storage";
        try {
          store = this === window.localStorage ? "localStorage" : this === window.sessionStorage ? "sessionStorage" : "storage";
        } catch (e) { /* ignore */ }
        window.__p5cStore.push({ store, m, args: Array.from(arguments).map(String) });
        return orig.apply(this, arguments);
      };
    });
  });
  safe(() => {
    const o = Navigator.prototype.sendBeacon;
    Navigator.prototype.sendBeacon = function (u, d) {
      log.push({ k: "beacon", url: String(u), data: d == null ? "" : typeof d === "string" ? d : "[non-string:" + Object.prototype.toString.call(d) + "]" });
      return o.apply(this, arguments);
    };
  });
  safe(() => {
    const O = window.WebSocket;
    function W(u, p) {
      log.push({ k: "ws", url: String(u) });
      const s = p === undefined ? new O(u) : new O(u, p);
      const send = s.send;
      s.send = function (d) {
        log.push({ k: "ws-send", data: typeof d === "string" ? d : "[binary]" });
        return send.apply(this, arguments);
      };
      return s;
    }
    W.prototype = O.prototype;
    ["CONNECTING", "OPEN", "CLOSING", "CLOSED"].forEach((k) => { W[k] = O[k]; });
    window.WebSocket = W;
  });
  safe(() => {
    window.__p5cOrig.idbOpen = IDBFactory.prototype.open;
    IDBFactory.prototype.open = function (n) {
      log.push({ k: "idb-open", name: String(n) });
      return window.__p5cOrig.idbOpen.apply(this, arguments);
    };
  });
  safe(() => {
    window.__p5cOrig.cachesOpen = CacheStorage.prototype.open;
    CacheStorage.prototype.open = function (n) {
      log.push({ k: "cache-open", name: String(n) });
      return window.__p5cOrig.cachesOpen.apply(this, arguments);
    };
    ["put", "add", "addAll"].forEach((m) => {
      const orig = Cache.prototype[m];
      Cache.prototype[m] = function (a) {
        log.push({ k: "cache-" + m, arg: typeof a === "string" ? a : a && a.url ? a.url : "[req]" });
        return orig.apply(this, arguments);
      };
    });
  });
  safe(() => {
    const d = Object.getOwnPropertyDescriptor(Document.prototype, "cookie");
    Object.defineProperty(Document.prototype, "cookie", {
      configurable: true, enumerable: d.enumerable, get: d.get,
      set: function (v) { log.push({ k: "cookie-set", v: String(v) }); return d.set.call(this, v); },
    });
  });
  safe(() => {
    ["pushState", "replaceState"].forEach((m) => {
      const orig = History.prototype[m];
      History.prototype[m] = function (s, t, u) {
        log.push({ k: "history-" + m, url: u == null ? "" : String(u) });
        return orig.apply(this, arguments);
      };
    });
  });
}

async function attachMonitors(pg) {
  const net = [];
  const wss = [];
  pg.on("request", (req) => {
    net.push({
      url: req.url(),
      method: req.method(),
      post: req.postData() || "",
      type: req.resourceType(),
      ts: Date.now(),
    });
  });
  pg.on("websocket", (ws) => {
    const rec = { url: ws.url(), frames: [] };
    wss.push(rec);
    ws.on("framesent", (f) => rec.frames.push(typeof f.payload === "string" ? f.payload : "[binary]"));
  });
  await pg.addInitScript(monitorInit);
  return { net, wss };
}

/** 另開一個同源分頁監聽 storage 事件：任何其他文件寫入 localStorage 都會在這裡留下紀錄。 */
async function attachStorageSpy(ctx) {
  const spy = await ctx.newPage();
  await spy.addInitScript(() => {
    window.__p5cSpy = [];
    window.addEventListener("storage", (e) => {
      window.__p5cSpy.push({ key: e.key, newValue: e.newValue, oldValue: e.oldValue, url: e.url });
    });
  });
  await spy.goto(BASE + "/404.html", { waitUntil: "domcontentloaded" });
  return spy;
}
const spyEvents = (spy) => spy.evaluate(() => window.__p5cSpy.slice());
const spyReset = (spy) => spy.evaluate(() => { window.__p5cSpy.length = 0; });

/** 傾印目前文件可見的全部持久化／網址狀態（localStorage、sessionStorage、IndexedDB、Cache Storage、Cookie、URL、window.name）。 */
async function collectState(pg) {
  const st = await pg.evaluate(async () => {
    const out = {
      mon: (window.__p5cMon || []).slice(),
      store: (window.__p5cStore || []).slice(),
      pageshow: (window.__p5cPageshow || []).slice(),
      local: {}, session: {}, idb: [], caches: [],
      href: location.href, search: location.search, hash: location.hash, windowName: window.name || "",
    };
    try { for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); out.local[k] = localStorage.getItem(k); } } catch (e) { out.localErr = String(e); }
    try { for (let i = 0; i < sessionStorage.length; i++) { const k = sessionStorage.key(i); out.session[k] = sessionStorage.getItem(k); } } catch (e) { out.sessionErr = String(e); }
    try {
      if (!indexedDB.databases) out.idbErr = "indexedDB.databases unsupported";
      else {
        const open = (window.__p5cOrig && window.__p5cOrig.idbOpen) || IDBFactory.prototype.open;
        for (const d of await indexedDB.databases()) {
          const rec = { name: d.name, version: d.version, stores: {} };
          try {
            const db = await new Promise((ok, bad) => { const r = open.call(indexedDB, d.name); r.onsuccess = () => ok(r.result); r.onerror = () => bad(r.error); r.onblocked = () => bad(new Error("blocked")); });
            for (const sn of Array.from(db.objectStoreNames)) {
              rec.stores[sn] = await new Promise((ok, bad) => {
                const q = db.transaction(sn, "readonly").objectStore(sn).getAll();
                q.onsuccess = () => { try { ok(JSON.stringify(q.result)); } catch (e) { ok("[unserializable]"); } };
                q.onerror = () => bad(q.error);
              });
            }
            db.close();
          } catch (e) { rec.err = String(e); }
          out.idb.push(rec);
        }
      }
    } catch (e) { out.idbErr = String(e); }
    try {
      const copen = (window.__p5cOrig && window.__p5cOrig.cachesOpen) || CacheStorage.prototype.open;
      for (const name of await caches.keys()) {
        const c = await copen.call(caches, name);
        const items = [];
        for (const r of await c.keys()) {
          let body = "";
          try { body = (await (await c.match(r)).clone().text()).slice(0, 20000); } catch (e) { body = "[unreadable]"; }
          items.push({ url: r.url, body });
        }
        out.caches.push({ name, items });
      }
    } catch (e) { out.cachesErr = String(e); }
    return out;
  });
  st.cookies = await pg.context().cookies();
  return st;
}

/** 比對用變體：原文與 encodeURIComponent 後的形式（小寫比對）。只用虛構標記，絕不使用真實金鑰。 */
function markerVariants(markers) {
  const s = new Set();
  for (const m of markers) {
    if (!m) continue;
    s.add(String(m).toLowerCase());
    s.add(encodeURIComponent(String(m)).toLowerCase());
  }
  return [...s];
}
function scanInto(out, where, blob, vs) {
  const low = String(blob).toLowerCase();
  for (const v of vs) if (low.includes(v)) out.push({ where, marker: v });
}
function scanLeaks(state, net, wss, markers) {
  const vs = markerVariants(markers);
  const out = [];
  for (const r of net) scanInto(out, "network " + r.method + " " + r.type + " " + r.url.slice(0, 100), r.url + " " + (r.post || ""), vs);
  for (const w of wss) scanInto(out, "websocket " + w.url.slice(0, 100), w.url + " " + w.frames.join(" "), vs);
  scanInto(out, "monitor(beacon/ws/idb/cache/cookie/history)", JSON.stringify(state.mon), vs);
  scanInto(out, "storage-writes(__p5cStore)", JSON.stringify(state.store), vs);
  scanInto(out, "localStorage content", JSON.stringify(state.local), vs);
  scanInto(out, "sessionStorage content", JSON.stringify(state.session), vs);
  scanInto(out, "indexedDB", JSON.stringify(state.idb), vs);
  scanInto(out, "cacheStorage", JSON.stringify(state.caches), vs);
  scanInto(out, "cookies", JSON.stringify(state.cookies), vs);
  scanInto(out, "url/query/hash", state.href + " " + state.search + " " + state.hash, vs);
  scanInto(out, "window.name", state.windowName, vs);
  return out;
}
async function leakReport(pg, net, wss, markers) {
  const state = await collectState(pg);
  return { state, leaks: scanLeaks(state, net, wss, markers) };
}
/** 工具本身不應有的寫入。排除 app.js 載入時的站台偏好：setItem("theme","light"|"dark") 與 removeItem("theme-unset")（不含使用者資料）。 */
function toolStorageWrites(state) {
  return state.store.filter((x) => !(x.m === "removeItem" && x.args[0] === "theme-unset") &&
    !(x.m === "setItem" && x.args[0] === "theme" && /^(light|dark)$/.test(x.args[1])));
}
/** 工具不應觸發的瀏覽器 API：sendBeacon、WebSocket、IndexedDB、Cache Storage、Cookie 寫入。 */
const monitorApiCalls = (state) => state.mon.filter((x) => ["beacon", "ws", "ws-send", "idb-open", "cache-open", "cache-put", "cache-add", "cache-addAll", "cookie-set"].includes(x.k));
// 站台偏好（非工具資料）；app.js 只有使用者切換主題／列表檢視時才會寫入
const SITE_PREF_KEYS = ["theme", "kb-view"];

/** DOM 前置條件：避免「根本沒填入敏感值」造成假 PASS。 */
function presentInFields(pg, markers) {
  return pg.evaluate((ms) => {
    const vals = Array.from(document.querySelectorAll("input, textarea")).map((e) => e.value || "");
    return ms.filter((m) => vals.some((v) => v.includes(m)));
  }, markers);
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

/**
 * 正向對照（positive control）：故意用虛構標記觸發每一種外洩管道，證明監控「抓得到」。
 * 若這裡任何一項 FAIL，代表監控失靈，後面所有「沒有外洩」的 PASS 都不可信。
 */
async function positiveControls(pg, ctx, spy, net, wss) {
  const CTRL = "P5C_CTRL_" + Date.now();
  const wsBase = BASE.replace(/^http/, "ws");
  const has = (rep, prefix) => rep.leaks.some((l) => l.where.startsWith(prefix));
  await pg.goto(BASE + "/tools/json-formatter/", { waitUntil: "networkidle" });
  net.length = 0; wss.length = 0; await spyReset(spy);

  // localStorage：setItem 包裝、內容傾印、跨分頁 storage 事件、直接屬性賦值（繞過 setItem）
  await pg.evaluate((m) => { localStorage.setItem("p5c_ctrl", m); }, CTRL);
  await pg.waitForTimeout(300);
  let rep = await leakReport(pg, net, wss, [CTRL]);
  const sp = await spyEvents(spy);
  R("control: localStorage.setItem caught by __p5cStore", has(rep, "storage-writes"), JSON.stringify(rep.state.store.slice(-1)));
  R("control: localStorage content dump finds marker", has(rep, "localStorage content"));
  R("control: storage event listener (second tab) sees marker", sp.some((e) => e.key === "p5c_ctrl" && e.newValue === CTRL), JSON.stringify(sp.slice(0, 2)));
  await pg.evaluate(() => { localStorage.removeItem("p5c_ctrl"); window.__p5cStore.length = 0; });
  await pg.evaluate((m) => { localStorage.p5cDirect = m; }, CTRL);
  rep = await leakReport(pg, net, wss, [CTRL]);
  R("control: direct property assignment (bypasses setItem) caught by content dump", has(rep, "localStorage content") && !has(rep, "storage-writes"), JSON.stringify(rep.leaks.slice(0, 2)));
  await pg.evaluate(() => { localStorage.removeItem("p5cDirect"); });

  // sessionStorage
  await pg.evaluate((m) => { sessionStorage.setItem("p5c_ctrl_s", m); }, CTRL);
  rep = await leakReport(pg, net, wss, [CTRL]);
  R("control: sessionStorage write caught (wrapper + dump)", has(rep, "storage-writes") && has(rep, "sessionStorage content"));
  await pg.evaluate(() => { sessionStorage.clear(); });

  // fetch／網路
  net.length = 0;
  await pg.evaluate((m) => fetch("/p5c-ctrl-fetch?q=" + encodeURIComponent(m)).catch(() => {}), CTRL);
  await pg.waitForTimeout(400);
  rep = await leakReport(pg, net, wss, [CTRL]);
  R("control: marked fetch caught by network monitor", has(rep, "network"), JSON.stringify(rep.leaks.slice(0, 1)));

  // sendBeacon
  net.length = 0;
  await pg.evaluate((m) => { navigator.sendBeacon("/p5c-ctrl-beacon", m); }, CTRL);
  await pg.waitForTimeout(500);
  rep = await leakReport(pg, net, wss, [CTRL]);
  R("control: sendBeacon caught by wrapper", rep.state.mon.some((x) => x.k === "beacon" && String(x.data).includes(CTRL)), JSON.stringify(rep.state.mon.slice(-1)));
  R("control: sendBeacon body caught by network monitor", has(rep, "network"), JSON.stringify(net.filter((r) => /beacon/.test(r.url)).slice(0, 1).map((r) => ({ type: r.type, post: r.post.slice(0, 40) }))));

  // WebSocket
  wss.length = 0;
  await pg.evaluate(({ m, base }) => { try { const w = new WebSocket(base + "/p5c-ctrl-ws?q=" + encodeURIComponent(m)); w.onerror = () => {}; w.onclose = () => {}; } catch (e) { /* ignore */ } }, { m: CTRL, base: wsBase });
  await pg.waitForTimeout(500);
  rep = await leakReport(pg, net, wss, [CTRL]);
  R("control: WebSocket URL caught by wrapper", rep.state.mon.some((x) => x.k === "ws" && x.url.toLowerCase().includes(CTRL.toLowerCase())), JSON.stringify(rep.state.mon.slice(-1)));
  R("control: WebSocket URL caught by Playwright websocket event", has(rep, "websocket"), "wss=" + wss.length);

  // Cookie
  await pg.evaluate((m) => { document.cookie = "p5c_ctrl=" + encodeURIComponent(m) + "; path=/"; }, CTRL);
  rep = await leakReport(pg, net, wss, [CTRL]);
  R("control: cookie write caught (wrapper + cookie jar)", has(rep, "cookies") && has(rep, "monitor"), JSON.stringify(rep.leaks.slice(0, 2)));
  await ctx.clearCookies();

  // IndexedDB
  await pg.evaluate((m) => new Promise((ok, bad) => {
    const r = indexedDB.open("p5cctrl", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("s");
    r.onsuccess = () => {
      const tx = r.result.transaction("s", "readwrite");
      tx.objectStore("s").put(m, "k");
      tx.oncomplete = () => { r.result.close(); ok(); };
      tx.onerror = () => bad(tx.error);
    };
    r.onerror = () => bad(r.error);
  }), CTRL);
  rep = await leakReport(pg, net, wss, [CTRL]);
  R("control: IndexedDB record caught by content dump", has(rep, "indexedDB"), "idb=" + rep.state.idb.map((d) => d.name).join(",") + (rep.state.idbErr ? " err=" + rep.state.idbErr : ""));
  R("control: indexedDB.open caught by wrapper", rep.state.mon.some((x) => x.k === "idb-open" && x.name === "p5cctrl"));
  await pg.evaluate(() => new Promise((ok) => { const r = indexedDB.deleteDatabase("p5cctrl"); r.onsuccess = r.onerror = r.onblocked = () => ok(); }));

  // Cache Storage
  await pg.evaluate(async (m) => {
    const c = await caches.open("p5cctrl");
    await c.put("/p5c-ctrl-cache?q=" + encodeURIComponent(m), new Response(m));
  }, CTRL);
  rep = await leakReport(pg, net, wss, [CTRL]);
  R("control: Cache Storage entry caught by content dump", has(rep, "cacheStorage"), "caches=" + rep.state.caches.map((c) => c.name).join(","));
  R("control: Cache.put caught by wrapper", rep.state.mon.some((x) => x.k === "cache-put"));
  await pg.evaluate(() => caches.delete("p5cctrl"));

  // URL query／hash
  await pg.evaluate((m) => { history.replaceState(null, "", "/tools/json-formatter/?q=" + encodeURIComponent(m) + "#h" + m); }, CTRL);
  rep = await leakReport(pg, net, wss, [CTRL]);
  R("control: URL query/hash caught", has(rep, "url/query/hash") && rep.state.mon.some((x) => x.k === "history-replaceState"), rep.state.href);

  // 清理後重新載入：不得殘留（否則會污染後續檢查）
  await ctx.clearCookies();
  net.length = 0; wss.length = 0; await spyReset(spy);
  await pg.goto(BASE + "/tools/json-formatter/", { waitUntil: "networkidle" });
  rep = await leakReport(pg, net, wss, [CTRL]);
  R("control: cleanup leaves no residue", rep.leaks.length === 0, JSON.stringify(rep.leaks.slice(0, 2)));
}

/** 受測流程：操作後同時檢查網路、儲存、IndexedDB、Cache、Cookie、URL、Beacon、WebSocket。 */
async function leakFlow(pg, spy, net, wss, label, urlPath, markers, action, expectInFields) {
  await pg.goto(BASE + urlPath, { waitUntil: "networkidle" });
  net.length = 0; wss.length = 0; await spyReset(spy);
  const since = Date.now();
  await action();
  if (expectInFields && expectInFields.length) {
    const present = await presentInFields(pg, expectInFields);
    R(label + " precondition: sensitive values are really in the fields", present.length === expectInFields.length, "present=" + present.length + "/" + expectInFields.length);
  }
  const rep = await leakReport(pg, net, wss, markers);
  const ext = externalAfter(net, since);
  const writes = toolStorageWrites(rep.state);
  const apis = monitorApiCalls(rep.state);
  const sp = await spyEvents(spy);
  const localKeys = Object.keys(rep.state.local).filter((k) => !SITE_PREF_KEYS.includes(k));
  const sessKeys = Object.keys(rep.state.session);
  R(label + " marker not in network/storage/IndexedDB/Cache/cookie/URL/beacon/WebSocket", rep.leaks.length === 0, JSON.stringify(rep.leaks.slice(0, 3)));
  R(label + " no external request, storage write, beacon, WebSocket, IndexedDB, Cache or cookie activity",
    ext.length === 0 && writes.length === 0 && apis.length === 0 && sp.length === 0 && localKeys.length === 0 && sessKeys.length === 0 && rep.state.idb.length === 0 && rep.state.caches.length === 0 && rep.state.cookies.length === 0 && wss.length === 0,
    JSON.stringify({ ext: ext.slice(0, 2).map((r) => r.url), writes: writes.length, apis: apis.length, storageEvents: sp.length, localKeys, sessKeys, idb: rep.state.idb.length, caches: rep.state.caches.length, cookies: rep.state.cookies.length, ws: wss.length }));
  return rep;
}

async function waitKbReady(pg) {
  await pg.waitForFunction(() => {
    const st = document.querySelector("[data-err-status]");
    return st && /已載入|載入失敗/.test(st.textContent || "");
  }, { timeout: 15000 });
}

/** Prefer condition waits over fixed timeouts after tool operate. */
async function waitToolSettled(pg, extraSel) {
  const sel = extraSel || "[data-result]:not([hidden]), .tk-msg-err, .tk-verdict.is-ok, .tk-verdict.is-bad, .tk-verdict.is-warn";
  await pg.waitForSelector(sel, { timeout: 15000 });
}

async function waitOutText(pg, sel) {
  await pg.waitForFunction((s) => {
    const el = document.querySelector(s);
    return el && String(el.textContent || "").trim().length > 0;
  }, sel, { timeout: 15000 });
}

async function main() {
  let browser;
  try {
    browser = await chromium.launch(launchOpts());
  } catch (e) {
    R("chromium.launch", false, String(e.message || e));
    fs.mkdirSync(path.dirname(OUT), { recursive: true });
    fs.writeFileSync(OUT, JSON.stringify({ results, base: BASE, commit_sha: HEAD_SHA }, null, 2));
    process.exit(1);
  }

  const ctx = await browser.newContext();
  const pg = await ctx.newPage();
  const { net, wss } = await attachMonitors(pg);
  const spy = await attachStorageSpy(ctx);

  // --- 先證明監控抓得到（正向對照），之後的「沒有外洩」才有意義 ---
  await positiveControls(pg, ctx, spy, net, wss);
  await pg.setViewportSize({ width: 1280, height: 800 });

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

  // 知識庫 JSON 必須帶資產版本（?v=）或不可 force-cache，否則資料更新會被舊快取卡住
  const toolUiSrc = await pg.evaluate(() => (document.querySelector('script[src*="tool-ui.js"]') || {}).src || "");
  const assetVer = (/[?&]v=([\w.-]+)/.exec(toolUiSrc) || [])[1] || "";
  R("error-codes kb fetch carries asset version (?v=)", !!assetVer && kbFetches.length === 1 && new RegExp("/data/api-error-codes\\.json\\?v=" + assetVer.replace(/\./g, "\\.") + "$").test(kbFetches[0].url),
    "assetVer=" + assetVer + " url=" + (kbFetches[0] ? kbFetches[0].url : "none"));
  const mdResp = await ctx.request.get(BASE + "/data/api-error-codes-sources.md");
  R("research notes (data/*.md) are not published", mdResp.status() === 404, "status=" + mdResp.status());
  const kbResp = await ctx.request.get(BASE + "/data/api-error-codes.json");
  const kbJson = await kbResp.json();
  const badHosts = kbJson.entries.map((e) => new URL(e.source_url).hostname).filter((h) => !/(^|\.)ecpay\.com\.tw$|^(www\.)?newebpay\.com$/.test(h));
  R("published kb: every source_url host is an official ecpay/newebpay domain", kbResp.status() === 200 && badHosts.length === 0, "bad=" + [...new Set(badHosts)].join(","));
  R("published kb: success codes are not business_error", !kbJson.entries.some((e) => e.api_scope === "business_error" && e.product === "b2c_invoice" && ["1", "4000003", "4000004"].includes(e.code)));

  // B2C 代碼 1 分成兩筆（Issue 成功／統編驗證成功）；成功碼顯示「成功回應碼」而非「業務錯誤」
  await pg.selectOption("[data-err-provider]", "ecpay");
  await pg.selectOption("[data-err-product]", "b2c_invoice");
  await pg.fill("#err-q", "1");
  await pg.click("[data-run]");
  await pg.waitForSelector("[data-err-list] .tk-err-card.is-exact", { timeout: 10000 });
  const exact1 = await pg.locator("[data-err-list] .tk-err-card.is-exact .tk-err-meta2").allInnerTexts();
  R("error-codes B2C code 1 is split into success + tax_id_verification", exact1.length === 2 && exact1.some((t) => /成功回應碼/.test(t)) && exact1.some((t) => /統編驗證/.test(t)) && !exact1.some((t) => /業務錯誤/.test(t)), JSON.stringify(exact1));
  await pg.fill("#err-q", "4000003");
  await pg.click("[data-run]");
  await pg.waitForSelector("[data-err-list] .tk-err-card.is-exact", { timeout: 10000 });
  const meta4 = await pg.locator("[data-err-list] .tk-err-card.is-exact .tk-err-meta2").allInnerTexts();
  R("error-codes 4000003 labelled as success response, not business error", meta4.length === 1 && /成功回應碼/.test(meta4[0]) && !/業務錯誤/.test(meta4[0]), JSON.stringify(meta4));
  await pg.selectOption("[data-err-provider]", "");
  await pg.selectOption("[data-err-product]", "");

  // 錯誤卡片：連結文字必須描述性、站內建議步驟必須標示、來源為官方網域
  await pg.fill("#err-q", "MPG01009");
  await pg.click("[data-run]");
  await pg.waitForSelector("[data-err-list] .tk-err-card.is-exact", { timeout: 10000 });
  const card = await pg.locator("[data-err-list] .tk-err-card.is-exact").first().evaluate((el) => ({
    actions: Array.from(el.querySelectorAll(".tk-err-actions a")).map((a) => (a.textContent || "").trim()),
    steps: Array.from(el.querySelectorAll(".tk-err-sec li")).map((li) => (li.textContent || "").trim()),
    srcHosts: Array.from(el.querySelectorAll('a[target="_blank"]')).map((a) => new URL(a.href).hostname),
  }));
  R("error-codes card links are descriptive (no bare 相關工具/相關教學)", card.actions.length >= 1 && card.actions.every((t) => t.length > 4 && !/^(相關工具|相關教學)$/.test(t) && /^(工具|教學)：.+/.test(t)), JSON.stringify(card.actions));
  R("error-codes site-authored steps marked （建議） (MPG01009)", card.steps.some((t) => t.startsWith("（建議）")), JSON.stringify(card.steps));
  R("error-codes MPG01009 source link is newebpay.com", card.srcHosts.length >= 1 && card.srcHosts.every((h) => /^(www\.)?newebpay\.com$/.test(h)), JSON.stringify(card.srcHosts));

  // exact search — 必須確認已真正跑完搜尋並出現預期卡片，而非只確認函式被呼叫
  net.length = 0;
  await pg.fill("#err-q", "10100058");
  await pg.click("[data-run]");
  await pg.waitForSelector("[data-err-list] .tk-err-card.is-exact, [data-err-list] .tk-err-card", { timeout: 10000 });
  const exactBody = await pg.locator("[data-err-list]").innerText().catch(() => "");
  const exactMeta = await pg.locator("[data-err-meta]").innerText().catch(() => "");
  const exactStatus = await pg.locator("[data-err-status]").innerText().catch(() => "");
  const exactCards = await pg.locator("[data-err-list] .tk-err-card").count();
  R(
    "error-codes exact code search completed with expected card",
    exactCards >= 1 && /10100058/.test(exactBody) && (/精確/.test(exactMeta) || /精確/.test(exactStatus) || /1\s*筆/.test(exactStatus + exactMeta)),
    JSON.stringify({ exactMeta: exactMeta.slice(0, 80), exactStatus: exactStatus.slice(0, 80), exactCards, body: exactBody.slice(0, 120) })
  );
  const searchNet = net.filter((r) => /\/data\/api-error-codes\.json/.test(r.url) || (!r.url.startsWith(BASE) && r.type !== "document"));
  R("error-codes search is local (no re-fetch)", searchNet.length === 0, JSON.stringify(searchNet.slice(0, 3)));

  // provider filter
  await pg.selectOption("[data-err-provider]", "newebpay");
  await pg.fill("#err-q", "");
  await pg.click("[data-run]");
  await pg.waitForSelector("[data-err-list] .tk-err-card, [data-err-empty]", { timeout: 10000 });
  const filterText = await pg.locator("[data-err-list]").innerText().catch(() => "");
  const filterEmpty = await pg.locator("[data-err-empty]").isVisible().catch(() => false);
  R("error-codes provider filter", /藍新|NewebPay|MPG|mpg/i.test(filterText) || (!filterEmpty && filterText.length > 0), filterText.slice(0, 120));

  // empty result
  await pg.selectOption("[data-err-provider]", "");
  await pg.fill("#err-q", "ZZZ_NO_SUCH_CODE_" + Date.now());
  await pg.click("[data-run]");
  await pg.waitForSelector("[data-err-empty]", { timeout: 10000 });
  const emptyVisible = await pg.locator("[data-err-empty]").isVisible();
  const emptyText = await pg.locator("[data-err-empty]").innerText();
  R("error-codes empty state", emptyVisible && /查無符合/.test(emptyText), emptyText.slice(0, 80));

  // --- JSON formatter ---
  await pg.goto(BASE + "/tools/json-formatter/", { waitUntil: "networkidle" });
  await pg.fill("#jf-in", '{"a":1,"b":2}');
  await pg.click("[data-run]");
  await waitOutText(pg, "#jf-out");
  const pretty = await pg.locator("#jf-out").innerText();
  R("json-formatter pretty", /"a"\s*:\s*1/.test(pretty) && /\n/.test(pretty), pretty.slice(0, 80));

  await pg.click("[data-jf-minify]");
  await waitOutText(pg, "#jf-out");
  const mini = await pg.locator("#jf-out").innerText();
  R("json-formatter minify", mini.replace(/\s/g, "") === '{"a":1,"b":2}' || (!/\n/.test(mini) && /"a":1/.test(mini)), mini);

  await pg.fill("#jf-in", '{"n":9007199254740993}');
  await pg.click("[data-run]");
  await waitOutText(pg, "#jf-out");
  const bigOut = await pg.locator("#jf-out").innerText();
  const bigWarn = await pg.locator(".tk-msg-warn").allInnerTexts().then((a) => a.join("\n")).catch(() => "");
  R("json-formatter big-int token preserved", bigOut.includes("9007199254740993"), bigOut.slice(0, 80));
  R("json-formatter big-int warning", /有損|Number|無法無損|無法被/.test(bigWarn), bigWarn.slice(0, 160) || "no .tk-msg-warn");

  await pg.fill("#jf-in", '{"a":1,"a":2}');
  await pg.click("[data-run]");
  await pg.waitForSelector(".tk-msg-warn, #jf-out:not(:empty)", { timeout: 10000 });
  const dupWarn = await pg.locator(".tk-msg-warn").allInnerTexts().then((a) => a.join("\n")).catch(() => "");
  R("json-formatter dup-key warning", /重複鍵/.test(dupWarn), dupWarn.slice(0, 120) || "no .tk-msg-warn");

  await pg.fill("#jf-in", '{"a":');
  await pg.click("[data-run]");
  await pg.waitForSelector(".tk-msg-err", { timeout: 10000 });
  const invMsg = await pg.locator(".tk-msg-err").allInnerTexts().then((a) => a.join("\n")).catch(() => "");
  R("json-formatter invalid JSON error", /語法錯誤|JSON/.test(invMsg), invMsg.slice(0, 160) || "no .tk-msg-err");

  // XSS via textContent (json output)
  await pg.evaluate(() => { window.__xssJson = 0; });
  await pg.fill("#jf-in", '{"x":"<img src=x onerror=window.__xssJson=1><script>window.__xssJson=1</script>"}');
  await pg.click("[data-run]");
  await waitOutText(pg, "#jf-out");
  const xssJson = await pg.evaluate(() => window.__xssJson === 1);
  const jfHtml = await pg.locator("#jf-out").evaluate((el) => el.innerHTML);
  R("json-formatter XSS textContent", !xssJson && !/<img|<script/i.test(jfHtml), "xss=" + xssJson + " htmlHasTag=" + /<img|<script/i.test(jfHtml));

  // --- URL codec ---
  await pg.goto(BASE + "/tools/url-encode-decode/", { waitUntil: "networkidle" });
  await pg.fill("#uc-in", "a b+c");
  await pg.check('input[name=uc-mode][value=form]');
  await pg.check('input[name=uc-dir][value=encode]');
  await pg.click("[data-run]");
  await waitOutText(pg, "#uc-out");
  const formOut = await pg.locator("#uc-out").innerText();
  R("urlcodec form encode", formOut.includes("+") || formOut.includes("%20"), formOut);

  await pg.check('input[name=uc-mode][value=uri]');
  await pg.fill("#uc-in", "測試 100%");
  await pg.click("[data-run]");
  await waitOutText(pg, "#uc-out");
  const uriOut = await pg.locator("#uc-out").innerText();
  R("urlcodec uri encode", /%/.test(uriOut), uriOut.slice(0, 80));

  await pg.check('input[name=uc-mode][value=ecpay]');
  await pg.fill("#uc-in", "Hello World!");
  await pg.click("[data-run]");
  await waitOutText(pg, "#uc-out");
  const ecOut = await pg.locator("#uc-out").innerText();
  R("urlcodec ecpay encode", ecOut.includes("+") && ecOut.includes("!"), ecOut);

  await pg.check('input[name=uc-mode][value=invoice]');
  await pg.fill("#uc-in", "測 試");
  await pg.click("[data-run]");
  await waitOutText(pg, "#uc-out");
  const invOut = await pg.locator("#uc-out").innerText();
  R("urlcodec invoice encode", /%/.test(invOut), invOut);

  // Form 編碼對齊 WHATWG（! ' ( ) ~ 一律百分比編碼）
  await pg.check('input[name=uc-dir][value=encode]');
  await pg.check('input[name=uc-mode][value=form]');
  await pg.fill("#uc-in", "!'()~ *");
  await pg.click("[data-run]");
  await waitOutText(pg, "#uc-out");
  const formSpecial = await pg.locator("#uc-out").innerText();
  const formExpect = await pg.evaluate(() => new URLSearchParams([["k", "!'()~ *"]]).toString().slice(2));
  R("urlcodec form encode matches URLSearchParams for ! ' ( ) ~", formSpecial === formExpect && formSpecial === "%21%27%28%29%7E+*", "got=" + formSpecial + " expect=" + formExpect);

  // 非法輸入：必須出現在錯誤訊息元素（.tk-msg-err）並且沒有輸出；不可用整頁文字比對（標題本身含「編碼」，永遠會通過）
  await pg.check('input[name=uc-dir][value=decode]');
  const illegalCases = [
    ["uri", "a%G1"], ["uri", "100%"], ["uri", "%E4%B8"], ["uri", "%FF"],
    ["form", "a%2"], ["form", "%C0%AF"],
    ["ecpay", "%zz"], ["invoice", "%"],
  ];
  for (const [mode, input] of illegalCases) {
    await pg.check('input[name=uc-mode][value=' + mode + ']');
    await pg.fill("#uc-in", input);
    await pg.click("[data-run]");
    await pg.waitForSelector("[data-errors] .tk-msg-err", { timeout: 10000 });
    const errEls = pg.locator("[data-errors] .tk-msg-err");
    const errN = await errEls.count();
    const errText = errN ? (await errEls.allInnerTexts()).join("\n") : "";
    const outText = (await pg.locator("#uc-out").innerText()).trim();
    const verdictShown = await pg.locator("[data-verdict]").isVisible().catch(() => false);
    R("urlcodec illegal input shows .tk-msg-err, no output (" + mode + " decode " + JSON.stringify(input) + ")",
      errN >= 1 && /^錯誤：/.test(errText) && /Decode|百分比|UTF-8|無法|非法|不完整|兩位十六進位/.test(errText) && outText === "" && !verdictShown,
      "errN=" + errN + " err=" + errText.slice(0, 90) + " out=" + JSON.stringify(outText.slice(0, 20)));
  }
  // 對照組：合法輸入不得出現 .tk-msg-err（避免斷言恆為真）
  await pg.check('input[name=uc-mode][value=uri]');
  await pg.fill("#uc-in", "%E4%BD%A0");
  await pg.click("[data-run]");
  await waitOutText(pg, "#uc-out");
  R("urlcodec valid decode has no .tk-msg-err and shows output", (await pg.locator("[data-errors] .tk-msg-err").count()) === 0 && (await pg.locator("#uc-out").innerText()).trim() === "你");
  // 未成對代理字元（無法用鍵盤輸入，直接寫入欄位值）
  await pg.evaluate(() => { document.querySelector("#uc-in").value = "ab\uD800"; });
  await pg.check('input[name=uc-dir][value=encode]');
  await pg.click("[data-run]");
  await pg.waitForSelector("[data-errors] .tk-msg-err", { timeout: 10000 });
  const surErr = await pg.locator("[data-errors] .tk-msg-err").allInnerTexts();
  R("urlcodec lone surrogate shows .tk-msg-err (encode)", surErr.length === 1 && /代理字元/.test(surErr[0]) && (await pg.locator("#uc-out").innerText()).trim() === "", surErr.join("|"));

  // --- 敏感資料外洩檢查：JSON 格式化／URL 編碼（只用虛構標記） ---
  await leakFlow(pg, spy, net, wss, "json-formatter", "/tools/json-formatter/", [MARKER], async () => {
    await pg.fill("#jf-in", '{"secret":"' + MARKER + '","n":1}');
    await pg.click("[data-run]");
    await waitOutText(pg, "#jf-out");
    await pg.click("[data-jf-minify]");
    await waitOutText(pg, "#jf-out");
    await pg.click("[data-jf-validate]");
    await waitToolSettled(pg, ".tk-verdict, .tk-msg-err, .tk-msg-warn, #jf-out:not(:empty)");
    await pg.click("[data-run]");
    await waitOutText(pg, "#jf-out");
  }, [MARKER]);
  const jfShown = await pg.locator("#jf-out").innerText();
  R("json-formatter marker really processed (output contains marker)", jfShown.includes(MARKER), jfShown.slice(0, 60));

  await leakFlow(pg, spy, net, wss, "url-codec", "/tools/url-encode-decode/", [MARKER], async () => {
    for (const mode of ["uri", "form", "ecpay", "invoice"]) {
      for (const dir of ["encode", "decode"]) {
        await pg.check('input[name=uc-mode][value=' + mode + ']');
        await pg.check('input[name=uc-dir][value=' + dir + ']');
        await pg.fill("#uc-in", MARKER + " a+b");
        await pg.click("[data-run]");
        await waitToolSettled(pg, "#uc-out:not(:empty), .tk-msg-err");
      }
    }
    await pg.check('input[name=uc-dir][value=encode]');
    await pg.check('input[name=uc-mode][value=uri]');
    await pg.fill("#uc-in", MARKER + " a+b");
    await pg.click("[data-run]");
    await waitOutText(pg, "#uc-out");
  }, [MARKER]);
  const ucShown = await pg.locator("#uc-out").innerText();
  R("url-codec marker really processed (output contains marker)", ucShown.includes(MARKER), ucShown.slice(0, 60));

  // --- Crypto tools: no sensitive fetch after compute ---
  const cryptoCases = [
    {
      name: "checkmacvalue",
      path: "/tools/ecpay-checkmacvalue/",
      markers: [MARKER, "pwFHCqoQZGmho4w6", "EkRm7iFT261dpevs"],
      after: async () => {
        await pg.click("[data-example]");
        await pg.click("[data-run]");
        await waitOutText(pg, "#cmv-result");
      },
    },
    {
      name: "invoice-aes",
      path: "/tools/ecpay-invoice-aes/",
      markers: [AES_KEY, AES_IV, MARKER],
      after: async () => {
        await pg.click("[data-example]");
        await pg.click("[data-run]");
        await waitToolSettled(pg, ".tk-verdict.is-ok, .tk-verdict.is-warn");
      },
    },
    {
      name: "tradeinfo",
      path: "/tools/newebpay-tradeinfo/",
      markers: [NP_KEY, NP_IV, MARKER],
      after: async () => {
        await pg.click("[data-example]");
        await pg.click("[data-run]");
        await waitOutText(pg, "#ti-info");
      },
    },
    {
      name: "tradesha",
      path: "/tools/newebpay-tradesha/",
      markers: [NP_KEY, NP_IV, MARKER],
      after: async () => {
        await pg.click("[data-example]");
        await pg.click("[data-run]");
        await waitOutText(pg, "#ts-result");
      },
    },
  ];

  for (const c of cryptoCases) {
    await leakFlow(pg, spy, net, wss, c.name, c.path, c.markers, c.after, c.markers.filter((m) => m !== MARKER));
  }

  // --- 發票封包產生器／錯誤代碼搜尋：同樣做標記字串外洩掃描（含陽性對照） ---
  await leakFlow(pg, spy, net, wss, "invoice-request", "/tools/ecpay-invoice-request/", [MARKER, AES_KEY, AES_IV], async () => {
    await pg.click("[data-example]");
    await pg.fill("#inv-key", AES_KEY);
    await pg.fill("#inv-iv", AES_IV);
    await pg.fill("#inv-mid", "MID_" + MARKER.slice(0, 16));
    await pg.fill("#inv-relate", "REL_" + MARKER.slice(0, 12));
    await pg.click("[data-run]");
    await waitOutText(pg, "#inv-aes");
  }, [AES_KEY, AES_IV, "MID_" + MARKER.slice(0, 16)]);
  const invAes = (await pg.locator("#inv-aes").innerText().catch(() => "")).trim();
  R("invoice-request marker really processed (AES output non-empty)", invAes.length > 8, "aesLen=" + invAes.length);

  await leakFlow(pg, spy, net, wss, "api-error-codes", "/tools/api-error-codes/", [MARKER], async () => {
    await waitKbReady(pg);
    await pg.fill("#err-q", MARKER);
    await pg.click("[data-run]");
    await waitToolSettled(pg, "[data-err-status], .tk-err-empty, .tk-err-card, [data-err-empty]");
  }, [MARKER]);
  const errStatus = await pg.locator("[data-err-status]").innerText().catch(() => "");
  const errEmptyVisible = await pg.locator("[data-err-empty], .tk-err-empty").first().isVisible().catch(() => false);
  const errEmptyText = await pg.locator("[data-err-empty], .tk-err-empty").first().innerText().catch(() => "");
  const errListHasMarker = await pg.locator("[data-err-list]").innerText().catch(() => "");
  // 虛構標記字串不應命中知識庫；必須看到「查無」類空狀態，且狀態／空區已更新
  R(
    "api-error-codes marker search completed (empty result for unknown marker)",
    errEmptyVisible && /查無符合|沒有|0\s*筆|無符合/.test(errEmptyText + errStatus) && !new RegExp(MARKER.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).test(errListHasMarker),
    JSON.stringify({ errStatus: errStatus.slice(0, 100), errEmptyVisible, errEmptyText: errEmptyText.slice(0, 80) })
  );

  // --- Webhook XSS textContent ---
  await pg.goto(BASE + "/tools/webhook-inspector/", { waitUntil: "networkidle" });
  await pg.evaluate(() => { window.__xssWh = 0; });
  const xss = '<img src=x onerror=window.__xssWh=1><script>window.__xssWh=1</script>RtnCode=1&CheckMacValue=DEAD';
  await pg.locator("textarea").first().fill(xss);
  if (await pg.locator("[data-run]").count()) await pg.click("[data-run]");
  await waitToolSettled(pg, "[data-result]:not([hidden]), .tk-msg-err");
  const xssWh = await pg.evaluate(() => window.__xssWh === 1);
  R("webhook XSS textContent", !xssWh, "xss=" + xssWh);
  await leakFlow(pg, spy, net, wss, "webhook-inspector", "/tools/webhook-inspector/", [MARKER], async () => {
    await pg.locator("textarea").first().fill("RtnCode=1&MerchantTradeNo=" + MARKER + "&TradeAmt=100");
    if (await pg.locator("[data-run]").count()) await pg.click("[data-run]");
    await waitToolSettled(pg, "[data-result]:not([hidden]), .tk-msg-err");
  }, [MARKER]);

  // --- BFCache / 離開頁面後清除 ---
  await pg.goto(BASE + "/tools/json-formatter/", { waitUntil: "networkidle" });
  await pg.fill("#jf-in", '{"keep":false}');
  await pg.evaluate(() => { if (window.ToolUI && window.ToolUI.wipe) window.ToolUI.wipe(); });
  const wiped = await pg.locator("#jf-in").inputValue();
  R("wipe() clears inputs", wiped === "", "value=" + JSON.stringify(wiped));

  // pageshow 監聽：只派發事件（不先呼叫 wipe），才能證明是監聽器在清除；persisted:false 不得清除
  await pg.fill("#jf-in", "persisted-false-keeps");
  await pg.evaluate(() => window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: false })));
  R("pageshow(persisted=false) does not wipe", (await pg.locator("#jf-in").inputValue()) === "persisted-false-keeps");
  await pg.fill("#jf-in", "persisted-test");
  await pg.evaluate(() => window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true })));
  const wiped2 = await pg.locator("#jf-in").inputValue().catch(() => "x");
  R("pageshow(persisted=true) listener wipes inputs (synthetic event)", wiped2 === "", "value=" + JSON.stringify(wiped2));
  await pg.fill("#jf-in", "pagehide-test");
  await pg.evaluate(() => window.dispatchEvent(new PageTransitionEvent("pagehide", { persisted: true })));
  R("pagehide listener wipes inputs (synthetic event)", (await pg.locator("#jf-in").inputValue()) === "");

  // 真實導覽：離開再 history.back()
  for (const [tag, urlPath, inSel, outSel, text] of [
    ["json-formatter", "/tools/json-formatter/", "#jf-in", "#jf-out", '{"secret":"' + MARKER + '"}'],
    ["url-codec", "/tools/url-encode-decode/", "#uc-in", "#uc-out", MARKER + " a b"],
    ["checkmacvalue", "/tools/ecpay-checkmacvalue/", null, null, null],
  ]) {
    await pg.goto(BASE + urlPath, { waitUntil: "networkidle" });
    let secretNote = "";
    if (inSel) {
      await pg.fill(inSel, text);
      await pg.click("[data-run]");
      await waitOutText(pg, outSel || "#jf-out");
    } else {
      await pg.click("[data-example]");
      await pg.click("[data-run]");
      await waitOutText(pg, "#cmv-result");
      secretNote = "example keys";
    }
    const pre = await presentInFields(pg, inSel ? [MARKER] : ["pwFHCqoQZGmho4w6"]);
    R("bfcache " + tag + " precondition: sensitive value in field before leaving", pre.length === 1, secretNote);
    net.length = 0;
    await pg.goto(BASE + "/tools/", { waitUntil: "networkidle" });
    // bfcache 還原不會觸發 load 事件，等 "load" 會逾時；改等 commit 後再輪詢
    await pg.goBack({ waitUntil: "commit" });
    await pg.waitForFunction(() => (window.__p5cPageshow || []).length >= 1 && document.readyState !== "loading", null, { timeout: 15000 });
    await pg.waitForTimeout(700);
    const back = await pg.evaluate((sels) => ({
      pageshow: window.__p5cPageshow || [],
      values: Array.from(document.querySelectorAll("input, textarea")).map((e) => e.value || ""),
      outText: sels.out ? ((document.querySelector(sels.out) || {}).textContent || "") : "",
    }), { out: outSel });
    const restored = back.pageshow.length >= 2 && back.pageshow[back.pageshow.length - 1] === true;
    const leftover = back.values.filter((v) => v.includes(MARKER) || v.includes("pwFHCqoQZGmho4w6"));
    R("bfcache " + tag + " back navigation: no sensitive input value restored", leftover.length === 0, "restoredFromBfcache=" + restored + " pageshow=" + JSON.stringify(back.pageshow));
    R("bfcache " + tag + " back navigation: output cleared", !back.outText.includes(MARKER) && !back.outText.includes("pwFHCqoQZGmho4w6") && (back.outText.trim() === "" || !inSel), "outLen=" + back.outText.length);
    if (restored) R("bfcache " + tag + " restored with pageshow.persisted=true and wipe cleared it", leftover.length === 0 && back.pageshow[back.pageshow.length - 1] === true);
    else R("bfcache " + tag + " real bfcache restore (pageshow.persisted)", "NOT_TESTED", "this browser/launch did not restore from bfcache; pageshow=" + JSON.stringify(back.pageshow));
    const repBack = await leakReport(pg, net, wss, [MARKER, "pwFHCqoQZGmho4w6"]);
    R("bfcache " + tag + " back navigation: no marker in network/storage/etc.", repBack.leaks.length === 0, JSON.stringify(repBack.leaks.slice(0, 2)));
  }

  // --- Overflow after operate: tradesha + invreq @ 390/320 ---
  for (const w of [390, 320]) {
    await pg.setViewportSize({ width: w, height: 844 });
    await pg.goto(BASE + "/tools/newebpay-tradesha/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await waitOutText(pg, "#ts-result");
    const wrap = pg.locator("[data-steps-wrap]");
    if (await wrap.count()) await wrap.evaluate((el) => { el.open = true; });
    const m1 = await pageOverflow(pg);
    R("overflow tradesha after operate @" + w, !m1.overflow, JSON.stringify(m1));

    await pg.goto(BASE + "/tools/ecpay-invoice-request/", { waitUntil: "networkidle" });
    await pg.click("[data-example]");
    await pg.click("[data-run]");
    await waitOutText(pg, "#inv-aes");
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
    commit_sha: HEAD_SHA,
    fail,
    pass,
    partial,
    notTested,
    results,
    generatedAt: new Date().toISOString(),
  };
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify(out, null, 2));
  console.log("HEAD=" + HEAD_SHA);
  console.log("Wrote", OUT, "PASS=" + pass, "FAIL=" + fail, "PARTIAL=" + partial, "NOT_TESTED=" + notTested);
  process.exit(fail ? 1 : 0);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
