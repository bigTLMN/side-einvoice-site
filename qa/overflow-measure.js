/**
 * Phase 5C P0-1: measure horizontal overflow after tool operations.
 * Usage:
 *   node overflow-measure.js [baseUrl] [--out <dir>] [--label <name>] [--sha <sha>]
 * Output never overwrites another commit's folder: artifacts/overflow/<sha>-<label>/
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

async function safeClick(page, sel) {
  const loc = page.locator(sel).first();
  if ((await loc.count()) === 0) return false;
  await loc.click({ timeout: 8000 }).catch(() => {});
  return true;
}

async function expandSteps(page) {
  const wrap = page.locator("[data-steps-wrap], details.tk-steps, .tk-steps");
  if (await wrap.count()) {
    await wrap.first().evaluate((el) => {
      if ("open" in el) el.open = true;
    }).catch(() => {});
  }
}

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
      act: async (p) => {
        await safeClick(p, "[data-example]");
        await safeClick(p, "[data-run]");
        await p.waitForSelector("#cmv-result:not(:empty)", { timeout: 12000 }).catch(() => {});
        await expandSteps(p);
      },
    },
    {
      id: "cmv-error",
      path: "/tools/ecpay-checkmacvalue/",
      act: async (p) => {
        await safeClick(p, "[data-example]");
        await p.fill("#cmv-hashkey", "x").catch(() => {});
        await safeClick(p, "[data-run]");
        await p.waitForTimeout(300);
      },
    },
    {
      id: "aes-encrypt",
      path: "/tools/ecpay-invoice-aes/",
      act: async (p) => {
        await safeClick(p, "[data-example]");
        await safeClick(p, 'input[value=encrypt], [data-mode=encrypt], button:has-text("加密")');
        await safeClick(p, "[data-run]");
        await p.waitForTimeout(600);
        await expandSteps(p);
      },
    },
    {
      id: "aes-decrypt",
      path: "/tools/ecpay-invoice-aes/",
      act: async (p) => {
        await safeClick(p, "[data-example]");
        const dec = p.locator('input[value=decrypt], [data-mode=decrypt], label:has-text("解密")').first();
        if (await dec.count()) await dec.click().catch(() => {});
        await safeClick(p, "[data-run]");
        await p.waitForTimeout(800);
      },
    },
    {
      id: "aes-long-b64",
      path: "/tools/ecpay-invoice-aes/",
      act: async (p) => {
        await safeClick(p, "[data-example]");
        await safeClick(p, "[data-run]");
        await p.waitForTimeout(500);
        await p.evaluate(() => {
          const out = document.querySelector("#aes-out, #aes-cipher, [data-out], textarea[readonly]");
          if (out && "value" in out) {
            out.value = (out.value || "A").repeat(80);
            out.dispatchEvent(new Event("input", { bubbles: true }));
          } else if (out) {
            out.textContent = (out.textContent || "QQ==").repeat(40);
          }
        });
      },
    },
    {
      id: "invreq-example",
      path: "/tools/ecpay-invoice-request/",
      act: async (p) => {
        await safeClick(p, "[data-example]");
        await safeClick(p, "[data-run]");
        await p.waitForSelector("#inv-aes:not(:empty), [data-out]:not(:empty)", { timeout: 15000 }).catch(() => {});
      },
    },
    {
      id: "tradeinfo-example",
      path: "/tools/newebpay-tradeinfo/",
      act: async (p) => {
        await safeClick(p, "[data-example]");
        await safeClick(p, "[data-run]");
        await p.waitForSelector("#ti-info:not(:empty)", { timeout: 15000 }).catch(() => {});
        await expandSteps(p);
      },
    },
    {
      id: "tradesha-long-sha",
      path: "/tools/newebpay-tradesha/",
      act: async (p) => {
        await safeClick(p, "[data-example]");
        await safeClick(p, "[data-run]");
        await p.waitForSelector("#ts-result:not(:empty)", { timeout: 12000 }).catch(() => {});
        await expandSteps(p);
      },
    },
    {
      id: "webhook-payload",
      path: "/tools/webhook-inspector/",
      act: async (p) => {
        await safeClick(p, "[data-example]");
        await safeClick(p, "[data-run]");
        await p.waitForTimeout(500);
      },
    },
    {
      id: "errcodes-search",
      path: "/tools/api-error-codes/",
      act: async (p) => {
        await p.waitForSelector("[data-tool=errcodes], #err-q", { timeout: 15000 }).catch(() => {});
        await p.fill("#err-q", "1").catch(() => {});
        await safeClick(p, "[data-run]");
        await p.waitForTimeout(500);
      },
    },
    {
      id: "json-format-long",
      path: "/tools/json-formatter/",
      act: async (p) => {
        const long = JSON.stringify({ a: "x".repeat(200), b: Array.from({ length: 30 }, (_, i) => i) });
        await p.fill("#jf-in", long).catch(() => {});
        await safeClick(p, "[data-run]");
        await p.waitForTimeout(400);
      },
    },
    {
      id: "url-long-b64ish",
      path: "/tools/url-encode-decode/",
      act: async (p) => {
        await p.fill("#uc-in", "測試 " + "A".repeat(180) + " !'()~").catch(() => {});
        await safeClick(p, "[data-run]");
        await p.waitForTimeout(400);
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
    const res = await page.goto(base + p, { waitUntil: "domcontentloaded", timeout: 20000 }).catch(() => null);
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
        await page.goto(args.base + c.path, { waitUntil: "networkidle", timeout: 45000 }).catch(() => {});
        await page.waitForSelector("[data-tool], .tk-hub-filters, .tk-page, main", { timeout: 12000 }).catch(() => {});
        if (c.act) await c.act(page);
        await page.waitForTimeout(350);
        const label = `${c.id}@${vp.w}@${theme}`;
        const m = await measure(page, label);
        const shotName = `${args.label}-${c.id}-${vp.w}-${theme}-dsf${vp.dsf}`;
        const s = await shot(page, shotName);
        const pngWide = s.pngW > vp.w * vp.dsf + 2;
        const row = {
          ...m,
          ...s,
          viewport: vp.w,
          dsf: vp.dsf,
          theme,
          path: c.path,
          caseId: c.id,
          pngWiderThanViewport: pngWide,
          pngNote: pngWide
            ? "fullPage PNG width exceeds CSS viewport; check deviceScaleFactor and DOM scrollWidth before treating as layout overflow"
            : null,
        };
        results.push(row);
        console.log(JSON.stringify({
          label,
          overflow: m.overflow,
          scrollWidth: m.scrollWidth,
          clientWidth: m.clientWidth,
          pngW: s.pngW,
          pngWiderThanViewport: pngWide,
          top: m.topOffenders[0] || null,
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
    overflow_cases: results.filter((r) => r.overflow).map((r) => r.label),
  };
  fs.writeFileSync(path.join(OUT, "measure.json"), JSON.stringify({ meta, results }, null, 2), "utf8");
  fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(summary, null, 2), "utf8");
  // legacy pointer (does not replace SHA folders)
  const legacy = path.join(__dirname, "overflow-baseline");
  fs.mkdirSync(legacy, { recursive: true });
  fs.writeFileSync(path.join(legacy, "LAST_RUN.txt"), `sha=${SHA} label=${args.label} out=${OUT}\n`, "utf8");

  await browser.close();
  console.log("WROTE", OUT);
  console.log("SUMMARY", JSON.stringify(summary));
  process.exit(summary.overflow_count ? 2 : 0);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
