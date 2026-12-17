/** Phase 6 browser acceptance, using an isolated preview; no payment request. */
"use strict";
const { chromium } = require("playwright-core");
const fs = require("node:fs");
const path = require("node:path");
const {extractSnippets, compareCode, checkToc} = require("./phase6_browser_checks");
const BASE = process.env.BASE || "http://127.0.0.1:18820";
const OUT = process.env.P6QA_OUT;
if (!OUT) throw new Error("P6QA_OUT must point to the evidence JSON file");
const ARTICLE = "/articles/newebpay-mpg-tutorial/";
const results = [];
const R = (name, ok, detail = "") => {
  results.push({name, status: ok ? "PASS" : "FAIL", detail});
  console.log(ok ? "PASS" : "FAIL", name, detail);
};
async function main() {
  const text = fs.readFileSync(path.join(__dirname, "../content/articles/2026-12-17-newebpay-mpg-tutorial.md"), "utf8");
  const snippets = extractSnippets(text);
  const browser = await chromium.launch({executablePath: process.env.CHROME || "chromium", args: ["--no-sandbox"]});
  try {
    for (const theme of ["light", "dark"]) for (const width of [1440, 390, 320]) {
      const label = width + " " + theme;
      const ctx = await browser.newContext({ viewport: {width, height: width < 600 ? 844 : 900},
                                             colorScheme: theme, reducedMotion: "reduce",
                                             permissions: ["clipboard-read", "clipboard-write"] });
      try {
        const pg = await ctx.newPage();
        const errs = [];
        pg.on("pageerror", e => errs.push(String(e)));
        pg.on("console", m => { if (m.type() === "error") errs.push(m.text()); });
        const response = await pg.goto(BASE + ARTICLE, {waitUntil: "networkidle"});
        R(label + " article HTTP 200", response.status() === 200);
        const info = await pg.evaluate(() => ({
          viewport: innerWidth, doc: document.documentElement.scrollWidth,
          h1: document.querySelectorAll("h1").length,
          learn: document.querySelectorAll(".learn li").length,
          lang: [...document.querySelectorAll(".lang-jump a")].map(a => a.getAttribute("href")),
          actualTheme: document.documentElement.dataset.theme || "system",
          sections: [...document.querySelectorAll(".content h2[id], .content h3[id]")].map(h => h.id),
          tables: document.querySelectorAll(".table-wrap").length,
          canonical: document.querySelector('link[rel=canonical]')?.href,
        }));
        R(label + " layout, title, learn, canonical, language links",
          info.doc <= info.viewport + 1 && info.actualTheme === theme && info.h1 === 1 && info.learn === 4 &&
          info.lang.length === 2 && info.lang.every(href => info.sections.includes(href.slice(1))) &&
          info.tables >= 3 && info.canonical === "https://einvoice.tmfdesk.com" + ARTICLE, JSON.stringify(info));
        const links = await pg.locator("#doc-toc a[href^='#']").evaluateAll(as => as.map(a => {
          const id = decodeURIComponent(a.hash.slice(1));
          const targets = [...document.querySelectorAll("[id]")].filter(el => el.id === id);
          const target = targets[0];
          return {id, top: a.classList.contains("toc-top"), dataToc: a.getAttribute("data-toc"),
            matches: targets.length, targetTag: target?.tagName || null, inContent: !!target?.closest(".content")};
        }));
        const toc = checkToc(info.sections, links);
        R(label + " TOC targets", toc.ok, JSON.stringify(toc));
        if (width < 600) {
          await pg.locator("[data-drawer='doc-toc']").click();
          R(label + " mobile TOC opens", await pg.locator("[data-drawer='doc-toc']").getAttribute("aria-expanded") === "true");
          await pg.locator("#doc-toc a[href^='#']").first().click();
          R(label + " mobile TOC closes on navigation", await pg.locator("[data-drawer='doc-toc']").getAttribute("aria-expanded") === "false");
        }
        for (const lang of ["js", "python"]) {
          const block = pg.locator(".code[data-lang='" + lang + "']");
          const displayed = compareCode(snippets[lang], await block.locator("pre code").textContent());
          R(label + " " + lang + " exact code block", displayed.ok, JSON.stringify(displayed));
          const lineButton = block.locator("[data-ln]");
          await lineButton.click();
          const lineNumbersOn = await lineButton.getAttribute("aria-pressed") === "true" &&
            await block.evaluate(el => el.classList.contains("show-ln"));
          // Seed the clipboard so stale content cannot accidentally pass.
          await pg.evaluate(probe => navigator.clipboard.writeText(probe), "p6qa clipboard probe " + label + " " + lang);
          await block.locator("[data-copy]").click();
          await block.locator("[data-copy].is-done").waitFor();
          const copied = compareCode(snippets[lang], await pg.evaluate(() => navigator.clipboard.readText()));
          R(label + " " + lang + " copy with line numbers", lineNumbersOn && copied.ok,
            JSON.stringify({...copied, lineNumbersOn}));
        }
        const noOverflow = await pg.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
        R(label + " no overflow after interaction", noOverflow);
        R(label + " no console or runtime errors", errs.length === 0, errs.join(" | "));
        if (process.env.P6_SHOTS) {
          fs.mkdirSync(process.env.P6_SHOTS, {recursive: true});
          await pg.evaluate(() => window.scrollTo(0, 0));
          await pg.screenshot({path: path.join(process.env.P6_SHOTS, "article-" + label.replace(" ", "-") + ".png"), fullPage: true});
        }
      } catch (e) {
        R(label + " browser flow", false, e.message);
      } finally { await ctx.close(); }
    }
    const pg = await browser.newPage({ viewport: {width: 1440, height: 900} });
    await pg.goto(BASE + "/");
    await pg.locator(".hdr [data-search-open]").click();
    await pg.locator("#sd-q").fill("藍新金流 MPG");
    const search = pg.locator("#sd-list a[href='" + ARTICLE + "']");
    await search.first().waitFor({state: "visible", timeout: 10000});
    R("new article discoverable in live search", await search.count() > 0);
    for (const slug of ["newebpay-tradeinfo", "newebpay-tradesha"]) {
      const resp = await pg.goto(BASE + "/tools/" + slug + "/", {waitUntil: "networkidle"});
      R(slug + " remains HTTP 200 and has backlink", resp.status() === 200 && await pg.locator("a[href='" + ARTICLE + "']").count() > 0);
      R(slug + " tool CSP preserved", /script-src 'self'/.test(resp.headers()["content-security-policy"] || ""));
    }
    await pg.close();
  } finally { await browser.close(); }
}
main().catch(e => R("unexpected error", false, String(e))).finally(() => {
  fs.mkdirSync(path.dirname(OUT), {recursive:true});
  fs.writeFileSync(OUT, JSON.stringify({base:BASE, results}, null, 2));
  const fail = results.filter(r => r.status === "FAIL").length;
  console.log("TOTAL", results.length, "PASS", results.length - fail, "FAIL", fail);
  process.exitCode = fail || !results.length ? 1 : 0;
});
