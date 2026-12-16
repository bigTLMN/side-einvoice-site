/**
 * Phase 5C P0-1 / fix2-g: measure horizontal overflow after tool operations.
 * Usage:
 *   node overflow-measure.js [baseUrl] [--out <dir>] [--label <name>] [--sha <sha>]
 * Output never overwrites another commit's folder:
 *   side-einvoice-phase5c-artifacts/overflow/<sha>-<label>/
 *
 * Failures are never swallowed: required clicks/fills/waits throw with case id.
 * Exit: 0 = no overflow & no assert fails; 1 = runner error; 2 = overflow;
 *       3 = assertFail (post-operate state not reached).
 */
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

function findChrome() {
  const candidates = [
    process.env.CHROME_PATH,
    process.env.CHROME,
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
  ].filter(Boolean);
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  try {
    const out = execSync(
      'reg query "HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\chrome.exe" /ve',
      { encoding: "utf8" }
    );
    const m = out.match(/REG_SZ\s+(.+\.exe)/i);
    if (m && fs.existsSync(m[1].trim())) return m[1].trim();
  } catch (_) {}
  throw new Error("Chrome/Edge not found for playwright-core");
}

function gitSha() {
  try {
    return execSync("git rev-parse --short=12 HEAD", { encoding: "utf8" }).trim();
  } catch (_) {
    return "unknown";
  }
}

function parseArgs(argv) {
  const out = { base: "http://127.0.0.1:8820", outDir: null, label: "measure", sha: null };
  const rest = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--out") out.outDir = argv[++i];
    else if (a === "--label") out.label = argv[++i];
    else if (a === "--sha") out.sha = argv[++i];
    else if (a.startsWith("http")) out.base = a.replace(/\/$/, "");
    else rest.push(a);
  }
  if (rest[0] && rest[0].startsWith("http")) out.base = rest[0].replace(/\/$/, "");
  return out;
}

const args = parseArgs(process.argv.slice(2));
const SHA = (args.sha || gitSha()).replace(/[^a-fA-F0-9]/g, "").slice(0, 12) || "unknown";
const ARTIFACTS = path.join(__dirname, "..", "..", "side-einvoice-phase5c-artifacts", "overflow");
const OUT = args.outDir || path.join(ARTIFACTS, `${SHA}-${args.label}`);
fs.mkdirSync(OUT, { recursive: true });

const assertFails = [];

function assert(caseId, cond, msg) {
  if (cond) return;
  const err = new Error(`[${caseId}] ${msg || "assertion failed"}`);
  err.caseId = caseId;
  err.assertFail = true;
  throw err;
}

async function expectSelector(page, caseId, sel, timeout = 12000) {
  try {
    await page.waitForSelector(sel, { timeout });
  } catch (e) {
    assert(caseId, false, `expected selector ${sel}: ${e.message}`);
  }
}

async function expectFn(page, caseId, fn, msg, timeout = 12000) {
  try {
    await page.waitForFunction(fn, null, { timeout });
  } catch (e) {
    assert(caseId, false, `${msg || "waitForFunction failed"}: ${e.message}`);
  }
}

async function click(page, caseId, sel, timeout = 8000) {
  const loc = page.locator(sel).first();
  const n = await loc.count();
  assert(caseId, n > 0, `click: missing ${sel}`);
  try {
    await loc.click({ timeout });
  } catch (e) {
    assert(caseId, false, `click ${sel}: ${e.message}`);
  }
}

async function fill(page, caseId, sel, value, timeout = 8000) {
  const loc = page.locator(sel).first();
  const n = await loc.count();
  assert(caseId, n > 0, `fill: missing ${sel}`);
  try {
    await loc.fill(String(value), { timeout });
  } catch (e) {
    assert(caseId, false, `fill ${sel}: ${e.message}`);
  }
}

async function checkRadio(page, caseId, sel) {
  const loc = page.locator(sel).first();
  assert(caseId, (await loc.count()) > 0, `radio missing ${sel}`);
  try {
    await loc.check({ timeout: 8000 });
  } catch (e) {
    // Some themes wrap the input; fall back to click
    try {
      await loc.click({ timeout: 8000, force: true });
    } catch (e2) {
      assert(caseId, false, `check ${sel}: ${e.message}; click: ${e2.message}`);
    }
  }
}

async function expandSteps(page, caseId) {
  const wrap = page.locator("[data-steps-wrap], details.tk-steps").first();
  if ((await wrap.count()) === 0) return false;
  await wrap.evaluate((el) => {
    if ("open" in el) el.open = true;
  });
  return true;
}

async function waitResultOk(page, caseId, extraSel) {
  const sel = extraSel
    ? `[data-result]:not([hidden]), ${extraSel}`
    : "[data-result]:not([hidden])";
  await expectSelector(page, caseId, sel);
  await expectFn(
    page,
    caseId,
    () => {
      const r = document.querySelector("[data-result]");
      const v = document.querySelector(".tk-verdict.is-ok, .tk-verdict.is-warn");
      const err = document.querySelector(".tk-msg-err");
      return !!(r && !r.hidden && (v || (r.textContent || "").trim().length > 0) && !err);
    },
    "post-operate: expected visible result without .tk-msg-err"
  );
}

async function waitErr(page, caseId) {
  await expectSelector(page, caseId, ".tk-msg-err, .tk-verdict.is-bad");
  const ok = await page.evaluate(() => {
    const err = document.querySelector(".tk-msg-err");
    const bad = document.querySelector(".tk-verdict.is-bad");
    return !!(err || bad);
  });
  assert(caseId, ok, "expected .tk-msg-err or .tk-verdict.is-bad");
}

async function waitCleared(page, caseId) {
  await expectFn(
    page,
    caseId,
    () => {
      const result = document.querySelector("[data-result]");
      const empty = document.querySelector("[data-empty]");
      const errs = document.querySelectorAll(".tk-msg-err");
      const fields = Array.from(document.querySelectorAll("[data-tool] input[type=text], [data-tool] input[type=password], [data-tool] textarea, .tk-page input[type=password], .tk-page textarea"));
      // Prefer tool root fields; fall back to password/textareas in page
      const scoped = document.querySelector("[data-tool]") || document.querySelector(".tk-page") || document.body;
      const inputs = Array.from(scoped.querySelectorAll("input[type=text], input[type=password], input[type=search], textarea"))
        .filter((el) => !el.closest("[data-tool-search], .site-search, #search, #sd-q"));
      const anyFilled = inputs.some((el) => (el.value || "").trim() !== "");
      const resultHidden = !result || result.hidden || !(result.textContent || "").trim();
      const emptyShown = !empty || !empty.hidden;
      return !anyFilled && resultHidden && emptyShown && errs.length === 0;
    },
    "data-reset did not clear fields/results"
  );
}

async function measure(page, label) {
  const m = await page.evaluate(() => {
    const doc = document.documentElement;
    const body = document.body;
    const vw = window.innerWidth;
    const offenders = [];
    for (const el of document.querySelectorAll("*")) {
      const r = el.getBoundingClientRect();
      if (r.width > vw + 1 || r.right > vw + 1) {
        const cs = getComputedStyle(el);
        offenders.push({
          tag: el.tagName,
          cls: (el.className && String(el.className).slice(0, 120)) || "",
          id: el.id || "",
          w: Math.round(r.width),
          right: Math.round(r.right),
          minWidth: cs.minWidth,
          overflowX: cs.overflowX,
          position: cs.position,
        });
      }
    }
    offenders.sort((a, b) => b.w - a.w);
    return {
      innerWidth: vw,
      clientWidth: doc.clientWidth,
      scrollWidth: doc.scrollWidth,
      bodyScrollWidth: body.scrollWidth,
      overflow: doc.scrollWidth > vw + 1 || body.scrollWidth > vw + 1,
      topOffenders: offenders.slice(0, 12),
    };
  });
  m.label = label;
  return m;
}

async function shot(page, name) {
  const p = path.join(OUT, name + ".png");
  await page.screenshot({ path: p, fullPage: true });
  const buf = fs.readFileSync(p);
  const w = buf.readUInt32BE(16);
  const h = buf.readUInt32BE(20);
  return { file: name + ".png", pngW: w, pngH: h, pngAnomaly: w > 0 };
}

/** Official-ish long plaintext → genuine long Base64 via the encrypt path (not string.repeat). */
const AES_LONG_PLAIN = JSON.stringify({
  Name: "OverflowMeasureLongPayload",
  ID: "A123456789",
  Note: "測".repeat(40) + "x".repeat(320),
  Items: Array.from({ length: 12 }, (_, i) => ({ i, sku: "SKU-" + i, qty: i + 1 })),
});

/** Build case list; skip paths that 404 on older commits. */
function buildCases(available) {
  const all = [
    {
      id: "tools-hub-initial",
      path: "/tools/",
      act: null,
    },
    {
      id: "cmv-example-steps",
      path: "/tools/ecpay-checkmacvalue/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "#cmv-result:not(:empty)");
        await expandSteps(p, id);
        await waitResultOk(p, id, "#cmv-result:not(:empty)");
      },
    },
    {
      id: "cmv-key-reveal",
      path: "/tools/ecpay-checkmacvalue/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await click(p, id, '[data-reveal="cmv-key"]');
        await expectFn(p, id, () => {
          const inp = document.getElementById("cmv-key");
          return inp && inp.type === "text" && inp.value.length > 0;
        }, "data-reveal did not show cmv-key");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "#cmv-result:not(:empty)");
        await expandSteps(p, id);
        await click(p, id, "[data-reveal-steps]");
        const confirm = p.locator("[data-confirm-yes]");
        if (await confirm.count()) await click(p, id, "[data-confirm-yes]");
        await expectFn(p, id, () => {
          const btn = document.querySelector("[data-reveal-steps]");
          const pres = Array.from(document.querySelectorAll("[data-steps] pre, .tk-steps pre"));
          const hasKeyish = pres.some((el) => /pwFHCqoQZGmho4w6|HashKey=/.test(el.textContent || ""));
          return btn && btn.getAttribute("aria-expanded") === "true" && hasKeyish;
        }, "data-reveal-steps did not show key material");
      },
    },
    {
      id: "cmv-verify-match",
      path: "/tools/ecpay-checkmacvalue/",
      act: async (p, id) => {
        await checkRadio(p, id, 'input[name=cmv-mode][value=verify]');
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, ".tk-verdict.is-ok");
        await expectFn(p, id, () => {
          const v = document.querySelector(".tk-verdict.is-ok");
          return v && !v.hidden && /一致/.test(v.textContent || "");
        }, "CMV verify match verdict missing");
      },
    },
    {
      id: "cmv-verify-mismatch",
      path: "/tools/ecpay-checkmacvalue/",
      act: async (p, id) => {
        await checkRadio(p, id, 'input[name=cmv-mode][value=verify]');
        await click(p, id, "[data-example]");
        await fill(p, id, "#cmv-supplied", "00".repeat(32));
        await click(p, id, "[data-run]");
        await expectSelector(p, id, ".tk-verdict.is-bad");
        await expectFn(p, id, () => {
          const v = document.querySelector(".tk-verdict.is-bad");
          return v && !v.hidden && /不一致/.test(v.textContent || "");
        }, "CMV verify mismatch verdict missing");
      },
    },
    {
      id: "cmv-error",
      path: "/tools/ecpay-checkmacvalue/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await fill(p, id, "#cmv-key", "");
        await click(p, id, "[data-run]");
        await waitErr(p, id);
      },
    },
    {
      id: "cmv-clear",
      path: "/tools/ecpay-checkmacvalue/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "#cmv-result:not(:empty)");
        await click(p, id, "[data-reset]");
        await waitCleared(p, id);
      },
    },
    {
      id: "aes-encrypt",
      path: "/tools/ecpay-invoice-aes/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await checkRadio(p, id, 'input[name=aes-mode][value=enc]');
        await click(p, id, "[data-run]");
        await expectSelector(p, id, ".tk-verdict.is-ok");
        await expandSteps(p, id);
        await waitResultOk(p, id);
      },
    },
    {
      id: "aes-decrypt",
      path: "/tools/ecpay-invoice-aes/",
      act: async (p, id) => {
        await checkRadio(p, id, 'input[name=aes-mode][value=dec]');
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, ".tk-verdict.is-ok, .tk-verdict.is-warn");
        await waitResultOk(p, id);
      },
    },
    {
      id: "aes-long-b64",
      path: "/tools/ecpay-invoice-aes/",
      act: async (p, id) => {
        await checkRadio(p, id, 'input[name=aes-mode][value=enc]');
        await click(p, id, "[data-example]");
        await fill(p, id, "#aes-plain", AES_LONG_PLAIN);
        await click(p, id, "[data-run]");
        await expectSelector(p, id, ".tk-verdict.is-ok");
        await expandSteps(p, id);
        await expectFn(p, id, () => {
          const steps = Array.from(document.querySelectorAll("[data-steps] li, .tk-steps li"));
          const last = steps[steps.length - 1];
          if (!last) return false;
          const pre = last.querySelector("pre");
          const t = (pre && pre.textContent) || "";
          // Genuine AES Base64: length grows with plaintext; reject tiny / synthetic pads
          return t.length >= 200 && /^[A-Za-z0-9+/]+=*$/.test(t.replace(/\s/g, ""));
        }, "aes-long-b64: expected long Base64 from real encrypt output in steps");
      },
    },
    {
      id: "aes-error",
      path: "/tools/ecpay-invoice-aes/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await fill(p, id, "#aes-key", "short");
        await click(p, id, "[data-run]");
        await waitErr(p, id);
      },
    },
    {
      id: "aes-clear",
      path: "/tools/ecpay-invoice-aes/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, ".tk-verdict.is-ok, .tk-verdict.is-warn");
        await click(p, id, "[data-reset]");
        await waitCleared(p, id);
      },
    },
    {
      id: "invreq-example",
      path: "/tools/ecpay-invoice-request/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "#inv-aes:not(:empty)");
        await waitResultOk(p, id, "#inv-aes:not(:empty)");
      },
    },
    {
      id: "invreq-error",
      path: "/tools/ecpay-invoice-request/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await fill(p, id, "#inv-key", "x");
        await click(p, id, "[data-run]");
        await waitErr(p, id);
      },
    },
    {
      id: "tradeinfo-example",
      path: "/tools/newebpay-tradeinfo/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "#ti-info:not(:empty)");
        await expandSteps(p, id);
        await waitResultOk(p, id, "#ti-info:not(:empty)");
      },
    },
    {
      id: "tradeinfo-decrypt",
      path: "/tools/newebpay-tradeinfo/",
      act: async (p, id) => {
        await checkRadio(p, id, 'input[name=ti-mode][value=dec]');
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "#ti-plain:not(:empty), [data-dec-out]:not([hidden])");
        await expectFn(p, id, () => {
          const plain = document.querySelector("#ti-plain");
          const v = document.querySelector(".tk-verdict.is-ok");
          return plain && (plain.textContent || "").trim().length > 0 && v && !v.hidden;
        }, "TradeInfo decrypt did not show plaintext");
      },
    },
    {
      id: "tradeinfo-error",
      path: "/tools/newebpay-tradeinfo/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await fill(p, id, "#ti-key", "short");
        await click(p, id, "[data-run]");
        await waitErr(p, id);
      },
    },
    {
      id: "tradeinfo-clear",
      path: "/tools/newebpay-tradeinfo/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "#ti-info:not(:empty)");
        await click(p, id, "[data-reset]");
        await waitCleared(p, id);
      },
    },
    {
      id: "tradesha-long-sha",
      path: "/tools/newebpay-tradesha/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "#ts-result:not(:empty)");
        await expandSteps(p, id);
        await expectFn(p, id, () => {
          const t = (document.querySelector("#ts-result") || {}).textContent || "";
          return /^[0-9A-F]{64}$/.test(t.trim());
        }, "TradeSha result is not 64 hex chars");
      },
    },
    {
      id: "tradesha-verify-match",
      path: "/tools/newebpay-tradesha/",
      act: async (p, id) => {
        await checkRadio(p, id, 'input[name=ts-mode][value=verify]');
        await click(p, id, "[data-example]");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, ".tk-verdict.is-ok");
        await expectFn(p, id, () => {
          const v = document.querySelector(".tk-verdict.is-ok");
          return v && !v.hidden && /一致/.test(v.textContent || "");
        }, "TradeSha verify match missing");
      },
    },
    {
      id: "tradesha-verify-mismatch",
      path: "/tools/newebpay-tradesha/",
      act: async (p, id) => {
        await checkRadio(p, id, 'input[name=ts-mode][value=verify]');
        await click(p, id, "[data-example]");
        await fill(p, id, "#ts-supplied", "00".repeat(32));
        await click(p, id, "[data-run]");
        await expectSelector(p, id, ".tk-verdict.is-bad");
        await expectFn(p, id, () => {
          const v = document.querySelector(".tk-verdict.is-bad");
          return v && !v.hidden && /不一致/.test(v.textContent || "");
        }, "TradeSha verify mismatch missing");
      },
    },
    {
      id: "tradesha-error",
      path: "/tools/newebpay-tradesha/",
      act: async (p, id) => {
        await click(p, id, "[data-example]");
        await fill(p, id, "#ts-key", "x");
        await click(p, id, "[data-run]");
        await waitErr(p, id);
      },
    },
    {
      id: "webhook-payload",
      path: "/tools/webhook-inspector/",
      act: async (p, id) => {
        await fill(
          p,
          id,
          "#wh-body",
          "RtnCode=1&MerchantTradeNo=OVERFLOWTEST01&TradeAmt=100&CheckMacValue=DEADBEEF"
        );
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "[data-result]:not([hidden])");
        await expectFn(p, id, () => {
          const r = document.querySelector("[data-result]");
          return r && !r.hidden && /RtnCode|MerchantTradeNo|參數|Payload/i.test(r.textContent || "");
        }, "webhook parse result missing");
      },
    },
    {
      id: "webhook-error",
      path: "/tools/webhook-inspector/",
      act: async (p, id) => {
        await fill(p, id, "#wh-body", "");
        await click(p, id, "[data-run]");
        await waitErr(p, id);
      },
    },
    {
      id: "errcodes-search",
      path: "/tools/api-error-codes/",
      act: async (p, id) => {
        await expectSelector(p, id, "[data-tool=errcodes], #err-q");
        await expectFn(p, id, () => {
          const st = document.querySelector("[data-err-status]");
          return st && /已載入|載入失敗/.test(st.textContent || "");
        }, "error-codes kb not ready");
        await fill(p, id, "#err-q", "1");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "[data-err-list] .tk-err-card, [data-err-empty]");
        await expectFn(p, id, () => {
          const cards = document.querySelectorAll("[data-err-list] .tk-err-card");
          const empty = document.querySelector("[data-err-empty]");
          return cards.length > 0 || (empty && !empty.hidden);
        }, "errcodes search produced no list/empty state");
      },
    },
    {
      id: "json-format-long",
      path: "/tools/json-formatter/",
      act: async (p, id) => {
        const long = JSON.stringify({ a: "x".repeat(200), b: Array.from({ length: 30 }, (_, i) => i) });
        await fill(p, id, "#jf-in", long);
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "#jf-out:not(:empty)");
        await expectFn(p, id, () => {
          const t = (document.querySelector("#jf-out") || {}).textContent || "";
          return t.length > 200 && /"a"/.test(t);
        }, "json formatter output missing/short");
      },
    },
    {
      id: "json-error",
      path: "/tools/json-formatter/",
      act: async (p, id) => {
        await fill(p, id, "#jf-in", '{"a":');
        await click(p, id, "[data-run]");
        await waitErr(p, id);
      },
    },
    {
      id: "url-long-b64ish",
      path: "/tools/url-encode-decode/",
      act: async (p, id) => {
        await fill(p, id, "#uc-in", "測試 " + "A".repeat(180) + " !'()~");
        await click(p, id, "[data-run]");
        await expectSelector(p, id, "#uc-out:not(:empty)");
        await expectFn(p, id, () => {
          const t = (document.querySelector("#uc-out") || {}).textContent || "";
          return t.length > 100;
        }, "url codec output missing/short");
      },
    },
    {
      id: "url-error",
      path: "/tools/url-encode-decode/",
      act: async (p, id) => {
        await checkRadio(p, id, 'input[name=uc-dir][value=decode]');
        await checkRadio(p, id, 'input[name=uc-mode][value=uri]');
        await fill(p, id, "#uc-in", "a%G1");
        await click(p, id, "[data-run]");
        await waitErr(p, id);
      },
    },
  ];
  return all.filter((c) => available.has(c.path));
}

async function probePaths(page, base) {
  const paths = [
    "/tools/",
    "/tools/ecpay-checkmacvalue/",
    "/tools/ecpay-invoice-aes/",
    "/tools/ecpay-invoice-request/",
    "/tools/newebpay-tradeinfo/",
    "/tools/newebpay-tradesha/",
    "/tools/webhook-inspector/",
    "/tools/api-error-codes/",
    "/tools/json-formatter/",
    "/tools/url-encode-decode/",
  ];
  const ok = new Set();
  for (const p of paths) {
    const res = await page.goto(base + p, { waitUntil: "domcontentloaded", timeout: 20000 });
    if (res && res.status() < 400) ok.add(p);
  }
  return ok;
}

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: findChrome(),
    args: ["--no-sandbox"],
  });
  const results = [];
  const meta = {
    commit_sha: SHA,
    label: args.label,
    base: args.base,
    out: OUT,
    created_at: new Date().toISOString(),
  };

  const probeCtx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const probePage = await probeCtx.newPage();
  const available = await probePaths(probePage, args.base);
  await probeCtx.close();
  meta.available_paths = [...available];

  const cases = buildCases(available);
  meta.case_ids = cases.map((c) => c.id);
  const themes = ["light", "dark"];
  const vps = [
    { w: 390, h: 844, dsf: 1 },
    { w: 320, h: 720, dsf: 1 },
  ];

  for (const theme of themes) {
    for (const vp of vps) {
      const context = await browser.newContext({
        viewport: { width: vp.w, height: vp.h },
        deviceScaleFactor: vp.dsf,
        colorScheme: theme,
      });
      const page = await context.newPage();
      await page.addInitScript((t) => {
        try { localStorage.setItem("theme", t); } catch (e) {}
        document.documentElement.setAttribute("data-theme", t);
      }, theme);

      for (const c of cases) {
        const label = `${c.id}@${vp.w}@${theme}`;
        let actOk = true;
        let actError = null;
        try {
          const res = await page.goto(args.base + c.path, { waitUntil: "networkidle", timeout: 45000 });
          assert(c.id, res && res.status() < 400, `goto ${c.path} status=${res && res.status()}`);
          await expectSelector(page, c.id, "[data-tool], .tk-hub-filters, .tk-page, main");
          if (c.act) await c.act(page, c.id);
        } catch (e) {
          actOk = false;
          actError = String(e && e.message || e);
          assertFails.push({ label, caseId: c.id, error: actError });
          console.error("ASSERT_FAIL", label, actError);
        }

        let m = { label, overflow: false, scrollWidth: 0, clientWidth: 0, topOffenders: [] };
        let s = { file: null, pngW: 0, pngH: 0, pngAnomaly: false };
        try {
          m = await measure(page, label);
          const shotName = `${args.label}-${c.id}-${vp.w}-${theme}-dsf${vp.dsf}`;
          s = await shot(page, shotName);
        } catch (e) {
          console.error("MEASURE_ERR", label, e.message || e);
          if (actOk) {
            actOk = false;
            actError = String(e.message || e);
            assertFails.push({ label, caseId: c.id, error: actError });
          }
        }

        const pngWide = s.pngW > vp.w * vp.dsf + 2;
        const row = {
          ...m,
          ...s,
          viewport: vp.w,
          dsf: vp.dsf,
          theme,
          path: c.path,
          caseId: c.id,
          actOk,
          actError,
          pngWiderThanViewport: pngWide,
          pngNote: pngWide
            ? "fullPage PNG width exceeds CSS viewport; check deviceScaleFactor and DOM scrollWidth before treating as layout overflow"
            : null,
        };
        results.push(row);
        console.log(JSON.stringify({
          label,
          actOk,
          overflow: m.overflow,
          scrollWidth: m.scrollWidth,
          clientWidth: m.clientWidth,
          pngW: s.pngW,
          pngWiderThanViewport: pngWide,
          top: m.topOffenders[0] || null,
          actError: actError || undefined,
        }));
      }
      await context.close();
    }
  }

  const summary = {
    ...meta,
    total: results.length,
    overflow_count: results.filter((r) => r.overflow).length,
    png_wide_count: results.filter((r) => r.pngWiderThanViewport).length,
    assert_fail_count: assertFails.length,
    assert_fails: assertFails,
    overflow_cases: results.filter((r) => r.overflow).map((r) => r.label),
    case_ids: meta.case_ids,
  };
  fs.writeFileSync(path.join(OUT, "measure.json"), JSON.stringify({ meta, results }, null, 2), "utf8");
  fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(summary, null, 2), "utf8");
  // Pointer only — do not write measure.json / pre-*.png into qa/overflow-baseline (fix2-h).
  const legacy = path.join(__dirname, "overflow-baseline");
  fs.mkdirSync(legacy, { recursive: true });
  fs.writeFileSync(path.join(legacy, "LAST_RUN.txt"), `sha=${SHA} label=${args.label} out=${OUT}\n`, "utf8");

  await browser.close();
  console.log("WROTE", OUT);
  console.log("SUMMARY", JSON.stringify(summary));
  if (assertFails.length) process.exit(3);
  process.exit(summary.overflow_count ? 2 : 0);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
