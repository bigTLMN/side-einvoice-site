/**
 * Phase 5C P0-1: measure horizontal overflow after tool operations.
 * Usage: node overflow-measure.js [baseUrl]
 */
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

function findChrome() {
  const candidates = [
    process.env.CHROME_PATH,
    "C:\\\\Program Files\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
    "C:\\\\Program Files (x86)\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
    "C:\\\\Program Files\\\\Microsoft\\\\Edge\\\\Application\\\\msedge.exe",
  ].filter(Boolean);
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  try {
    const out = execSync(
      'reg query "HKEY_LOCAL_MACHINE\\\\SOFTWARE\\\\Microsoft\\\\Windows\\\\CurrentVersion\\\\App Paths\\\\chrome.exe" /ve',
      { encoding: "utf8" }
    );
    const m = out.match(/REG_SZ\\s+(.+\\.exe)/i);
    if (m && fs.existsSync(m[1].trim())) return m[1].trim();
  } catch (_) {}
  throw new Error("Chrome/Edge not found for playwright-core");
}

const BASE = process.argv[2] || "http://127.0.0.1:8810";
const OUT = path.join(__dirname, "overflow-baseline");
fs.mkdirSync(OUT, { recursive: true });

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
  // PNG IHDR width at bytes 16-19
  const w = buf.readUInt32BE(16);
  const h = buf.readUInt32BE(20);
  return { file: name + ".png", pngW: w, pngH: h };
}

async function runTool(page, tool, action) {
  await page.goto(BASE + tool, { waitUntil: "networkidle" });
  await page.waitForSelector("[data-tool], .tk-hub-filters, .tk-page", { timeout: 15000 }).catch(() => {});
  if (action) await action(page);
  await page.waitForTimeout(400);
}

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: findChrome(),
    args: ["--no-sandbox"],
  });
  const results = [];
  for (const vp of [{ w: 390, h: 844, dsf: 1 }, { w: 320, h: 720, dsf: 1 }]) {
    const context = await browser.newContext({
      viewport: { width: vp.w, height: vp.h },
      deviceScaleFactor: vp.dsf,
      colorScheme: "light",
    });
    const page = await context.newPage();

    const cases = [
      {
        id: "tradesha-example",
        path: "/tools/newebpay-tradesha/",
        act: async (p) => {
          await p.click("[data-example]");
          await p.click("[data-run]");
          await p.waitForSelector("#ts-result:not(:empty)", { timeout: 10000 });
          const wrap = p.locator("[data-steps-wrap]");
          if (await wrap.count()) await wrap.evaluate((el) => { el.open = true; });
        },
      },
      {
        id: "invreq-example",
        path: "/tools/ecpay-invoice-request/",
        act: async (p) => {
          await p.click("[data-example]");
          await p.click("[data-run]");
          await p.waitForSelector("#inv-aes:not(:empty)", { timeout: 15000 });
        },
      },
      {
        id: "tradeinfo-example",
        path: "/tools/newebpay-tradeinfo/",
        act: async (p) => {
          await p.click("[data-example]");
          await p.click("[data-run]");
          await p.waitForSelector("#ti-info:not(:empty)", { timeout: 15000 });
        },
      },
      {
        id: "cmv-example",
        path: "/tools/ecpay-checkmacvalue/",
        act: async (p) => {
          await p.click("[data-example]");
          await p.click("[data-run]");
          await p.waitForSelector("#cmv-result:not(:empty)", { timeout: 10000 });
        },
      },
      {
        id: "tools-hub",
        path: "/tools/",
        act: null,
      },
    ];

    for (const c of cases) {
      await runTool(page, c.path, c.act);
      const m = await measure(page, `${c.id}@${vp.w}`);
      const s = await shot(page, `pre-${c.id}-${vp.w}`);
      results.push({ ...m, ...s, viewport: vp.w, dsf: vp.dsf });
      console.log(
        JSON.stringify({
          label: m.label,
          overflow: m.overflow,
          scrollWidth: m.scrollWidth,
          clientWidth: m.clientWidth,
          pngW: s.pngW,
          top: m.topOffenders[0],
        })
      );
    }
    await context.close();
  }
  fs.writeFileSync(path.join(OUT, "measure.json"), JSON.stringify(results, null, 2), "utf8");
  await browser.close();
  const bad = results.filter((r) => r.overflow || r.pngW > r.viewport + 2);
  console.log("SUMMARY overflow_or_wide_png=", bad.length, "/", results.length);
  process.exit(bad.length ? 2 : 0);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
