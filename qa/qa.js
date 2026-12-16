
// 自動化 QA：6 個寬度 × 5 頁 × 淺/深色，截圖 + 溢出/console/連結/功能測試
const { chromium } = require('playwright-core');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:8797';
const OUT = process.env.OUT || '/workspace/einvoice-redesign/shots/after';
const PAGES = { home: '/', articles: '/articles/', article: '/articles/ecpay-einvoice-api-tutorial/', article2: '/articles/ecpay-checkmacvalue-guide/', services: '/services/', about: '/about/' };
const WIDTHS = [1920, 1440, 1024, 768, 390, 320];
const results = []; const R = (name, status, detail) => { results.push({ name, status, detail: detail || '' }); };
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  // ---- 1) 截圖 + 溢出 + console
  for (const theme of ['light', 'dark']) for (const w of WIDTHS) {
    const ctx = await b.newContext({ viewport: { width: w, height: w < 700 ? 844 : 900 }, colorScheme: theme });
    for (const [n, p] of Object.entries(PAGES)) {
      const pg = await ctx.newPage(); const errs = [];
      pg.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
      pg.on('pageerror', e => errs.push(String(e)));
      pg.on('response', r => { if (r.status() >= 400) errs.push(r.status() + ' ' + r.url()); });
      await pg.goto(BASE + p, { waitUntil: 'networkidle' });
      await pg.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 500) { scrollTo(0, y); await new Promise(r => setTimeout(r, 40)); } scrollTo(0, 0); });
      await pg.waitForTimeout(700);
      const ov = await pg.evaluate(() => {
        const W = document.documentElement.clientWidth, sw = document.documentElement.scrollWidth, bad = [];
        document.querySelectorAll('body *').forEach(el => {
          const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden' || cs.position === 'fixed') return;
          if (el.closest('pre,.table-wrap,.drawer,.sd,svg,.flow-code')) return;
          const r = el.getBoundingClientRect(); if (r.width && (r.right > W + 1 || r.left < -1)) bad.push((el.className && el.className.baseVal === undefined ? el.className : el.tagName) + ':' + Math.round(r.right));
        });
        return { sw, W, bad: bad.slice(0, 5) };
      });
      const dir = OUT + '/' + theme + '/' + w; fs.mkdirSync(dir, { recursive: true });
      await pg.screenshot({ path: dir + '/' + n + '.png', fullPage: true });
      const tag = theme + ' ' + w + ' ' + n;
      R('overflow ' + tag, ov.sw <= ov.W && !ov.bad.length ? 'PASS' : 'FAIL', ov.sw > ov.W ? 'scrollWidth ' + ov.sw + '>' + ov.W + ' ' + ov.bad.join(',') : ov.bad.join(','));
      R('console ' + tag, errs.length ? 'FAIL' : 'PASS', errs.slice(0, 3).join(' | '));
      await pg.close();
    }
    await ctx.close();
  }
  // ---- 2) 失效連結（站內全爬 + 錨點）
  {
    const ctx = await b.newContext(); const pg = await ctx.newPage();
    const seen = new Set(), queue = ['/'], broken = [], anchors = [];
    while (queue.length) {
      const p = queue.shift(); if (seen.has(p)) continue; seen.add(p);
      const resp = await pg.goto(BASE + p, { waitUntil: 'domcontentloaded' });
      if (!resp || resp.status() >= 400) { broken.push(p + ' ' + (resp && resp.status())); continue; }
      if (!(resp.headers()['content-type'] || '').includes('html')) continue;
      const links = await pg.evaluate(() => Array.from(document.querySelectorAll('a[href]')).map(a => a.getAttribute('href')));
      const ids = await pg.evaluate(() => Array.from(document.querySelectorAll('[id]')).map(e => e.id));
      for (const h of links) {
        if (/^(mailto:|https?:\/\/(?!127\.0\.0\.1))/.test(h)) continue;
        const u = new URL(h, BASE + p); const path = u.pathname;
        if (u.hash && path === new URL(BASE + p).pathname && h.startsWith('#')) { if (!ids.includes(decodeURIComponent(u.hash.slice(1)))) broken.push(p + ' -> ' + h + ' (anchor)'); continue; }
        if (u.hash) anchors.push([path, decodeURIComponent(u.hash.slice(1)), p]);
        if (!seen.has(path)) queue.push(path);
      }
    }
    for (const [path, id, from] of anchors) {
      await pg.goto(BASE + path, { waitUntil: 'domcontentloaded' });
      if (!(await pg.$('[id="' + id + '"]'))) broken.push(from + ' -> ' + path + '#' + id + ' (anchor)');
    }
    R('broken links (crawled ' + seen.size + ' URLs, ' + anchors.length + ' cross-page anchors)', broken.length ? 'FAIL' : 'PASS', broken.slice(0, 10).join(' | '));
    // 外部連結僅列出數量（不在此測試外網）
    await ctx.close();
  }
  // ---- 3) 功能測試
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, permissions: ['clipboard-read', 'clipboard-write'] });
  const pg = await ctx.newPage();
  try {
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    await pg.keyboard.press('Control+K'); await pg.waitForSelector('#search:not([hidden])', { timeout: 2000 });
    await pg.fill('#sd-q', 'CheckMacValue'); await pg.waitForTimeout(300);
    const n = await pg.$$eval('.sd-item', x => x.length); const marks = await pg.$$eval('.sd-item mark', x => x.length);
    fs.mkdirSync(OUT + '/features', { recursive: true }); await pg.screenshot({ path: OUT + '/features/cmdk-search.png' });
    await pg.keyboard.press('ArrowDown'); await pg.keyboard.press('Enter'); await pg.waitForLoadState('domcontentloaded'); await pg.waitForTimeout(300);
    const url = pg.url();
    R('Ctrl+K search: opens, results highlight, arrow+Enter navigates', n > 0 && marks > 0 && url.includes('/articles/') ? 'PASS' : 'FAIL', n + ' results, ' + marks + ' marks, went to ' + url.replace(BASE, ''));
    await pg.keyboard.press('Meta+K'); await pg.waitForTimeout(200);
    const metaOpen = await pg.$eval('#search', e => !e.hidden); await pg.keyboard.press('Escape'); await pg.waitForTimeout(150);
    const closed = await pg.$eval('#search', e => e.hidden);
    R('Cmd+K opens / Esc closes', metaOpen && closed ? 'PASS' : 'FAIL');
    await pg.keyboard.press('Control+K'); await pg.fill('#sd-q', 'zzzz不存在'); await pg.waitForTimeout(200);
    R('search empty state', (await pg.$('.sd-empty')) ? 'PASS' : 'FAIL'); await pg.keyboard.press('Escape');
  } catch (e) { R('Ctrl+K search', 'FAIL', e.message.slice(0, 120)); }
  try {
    await pg.goto(BASE + '/articles/ecpay-checkmacvalue-guide/', { waitUntil: 'networkidle' });
    const blk = (await pg.$$('.code'))[3];
    const expected = await blk.$eval('code', c => c.textContent);
    await blk.scrollIntoViewIfNeeded(); await (await blk.$('[data-copy]')).click(); await pg.waitForTimeout(200);
    const clip = await pg.evaluate(() => navigator.clipboard.readText());
    const label = await blk.$eval('.code-copy-t', e => e.textContent); const toast = await pg.$('.toast');
    await pg.screenshot({ path: OUT + '/features/copy-toast.png' });
    R('code copy button copies exact code + success feedback', clip === expected && label === '已複製' && toast ? 'PASS' : 'FAIL', 'len ' + clip.length + '/' + expected.length + ' label=' + label);
    await (await blk.$('[data-ln]')).click(); const ln = await blk.evaluate(e => e.classList.contains('show-ln'));
    await blk.screenshot({ path: OUT + '/features/code-line-numbers.png' });
    R('code line-number toggle', ln ? 'PASS' : 'FAIL');
    const hasHl = await pg.$$eval('.code .tok-kw, .code .tok-str', x => x.length);
    R('syntax highlighting tokens present', hasHl > 10 ? 'PASS' : 'FAIL', hasHl + ' tokens');
    // TOC scroll spy + sticky offset
    const target = await pg.$$eval('[data-toc]', a => a[4].getAttribute('data-toc'));
    await pg.click('.doc-toc [data-toc="' + target + '"]'); await pg.waitForTimeout(700);
    const act = await pg.$eval('.doc-toc a.is-active', a => a.getAttribute('data-toc'));
    const top = await pg.$eval('[id="' + target + '"]', e => e.getBoundingClientRect().top);
    const hh = await pg.$eval('.hdr', e => e.offsetHeight);
    R('TOC click jumps + scroll spy marks section + heading not hidden under sticky header', act === target && top >= hh ? 'PASS' : 'FAIL', 'active=' + act + ' target=' + target + ' headingTop=' + Math.round(top) + ' hdr=' + hh);
    await pg.screenshot({ path: OUT + '/features/toc-scrollspy.png' });
    // 左側導覽收合
    await pg.click('.doc-side .sn-toggle'); const hid = await pg.$eval('.doc-side .sn-list', e => e.hidden);
    await pg.click('.doc-side .sn-toggle'); const shown = await pg.$eval('.doc-side .sn-list', e => !e.hidden);
    R('left nav collapse/expand', hid && shown ? 'PASS' : 'FAIL');
    R('left nav marks current article', (await pg.$('.doc-side a[aria-current=page]')) ? 'PASS' : 'FAIL');
  } catch (e) { R('article features', 'FAIL', e.message.slice(0, 160)); }
  try {
    await pg.goto(BASE + '/articles/', { waitUntil: 'networkidle' });
    const vis = () => pg.$$eval('.kb-grid .acard', x => x.filter(e => !e.hidden).length);
    const all = await vis();
    await pg.click('.fchip[data-value=logistics]'); const nLog = await vis(); const u1 = pg.url();
    await pg.click('.fchip[data-value=logistics]');
    await pg.click('.fchip[data-filter=lang][data-value=PHP]'); const nPhp = await vis();
    await pg.click('.kb-fhd [data-filter-clear]');
    await pg.fill('#kb-q', '折讓'); await pg.waitForTimeout(150); const nQ = await vis();
    await pg.fill('#kb-q', 'qqqqq'); await pg.waitForTimeout(150); const empty = await pg.$eval('.kb-empty', e => !e.hidden);
    await pg.fill('#kb-q', '');
    await pg.goto(BASE + '/articles/?topic=payment', { waitUntil: 'networkidle' }); const nPay = await vis();
    const pressed = await pg.$eval('.fchip[data-value=payment]', e => e.getAttribute('aria-pressed'));
    await pg.screenshot({ path: OUT + '/features/list-filter-payment.png' });
    R('article list filters (topic/lang), search, empty state, URL param preset', nLog === 1 && u1.includes('topic=logistics') && nPhp === 1 && nQ >= 1 && empty && nPay === 2 && pressed === 'true' ? 'PASS' : 'FAIL',
      'all(no filter, excl featured)=' + all + ' logistics=' + nLog + ' php=' + nPhp + ' q折讓=' + nQ + ' payment=' + nPay);
    await pg.selectOption('#kb-sort', 'date'); R('sort select works', pg.url().includes('sort=date') ? 'PASS' : 'FAIL');
    R('load-more hidden when <= 8 results (real pagination, not fake button)', await pg.$eval('#kb-more', e => e.hidden) ? 'PASS' : 'FAIL');
  } catch (e) { R('list features', 'FAIL', e.message.slice(0, 160)); }
  try {
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    await pg.click('[data-theme-toggle]'); const t1 = await pg.$eval('html', e => e.dataset.theme);
    await pg.reload({ waitUntil: 'networkidle' }); const t2 = await pg.$eval('html', e => e.dataset.theme);
    await pg.click('[data-theme-toggle]'); const t3 = await pg.$eval('html', e => e.dataset.theme);
    R('dark mode toggle + remembered after reload', t1 === 'dark' && t2 === 'dark' && t3 === 'light' ? 'PASS' : 'FAIL', [t1, t2, t3].join('>'));
  } catch (e) { R('theme', 'FAIL', e.message); }
  // 行動版選單 + 抽屜
  const m = await b.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  const mp = await m.newPage();
  try {
    await mp.goto(BASE + '/', { waitUntil: 'networkidle' });
    await mp.click('[data-menu-toggle]'); const open = await mp.$eval('#mnav', e => !e.hidden);
    await mp.screenshot({ path: OUT + '/features/mobile-menu.png' });
    await mp.click('#mnav a[href="/services/"]'); await mp.waitForLoadState('domcontentloaded');
    R('mobile collapsible menu opens and navigates', open && mp.url().endsWith('/services/') ? 'PASS' : 'FAIL');
    await mp.goto(BASE + '/articles/ecpay-einvoice-api-tutorial/', { waitUntil: 'networkidle' });
    await mp.click('[data-drawer=doc-toc]'); await mp.waitForTimeout(400);
    const tocOpen = await mp.$eval('#doc-toc', e => e.classList.contains('is-open'));
    await mp.screenshot({ path: OUT + '/features/mobile-toc-drawer.png' });
    await mp.click('#doc-toc [data-toc]'); await mp.waitForTimeout(500);
    const closedAfter = await mp.$eval('#doc-toc', e => !e.classList.contains('is-open'));
    await mp.click('[data-drawer=doc-nav]'); await mp.waitForTimeout(400);
    const navOpen = await mp.$eval('#doc-nav', e => e.classList.contains('is-open'));
    await mp.screenshot({ path: OUT + '/features/mobile-nav-drawer.png' });
    await mp.keyboard.press('Escape');
    R('mobile article drawers (nav + TOC) open/close', tocOpen && closedAfter && navOpen ? 'PASS' : 'FAIL');
    await mp.click('.search-btn'); const so = await mp.$eval('#search', e => !e.hidden);
    await mp.fill('#sd-q', '發票'); await mp.waitForTimeout(300);
    await mp.screenshot({ path: OUT + '/features/mobile-search.png' });
    R('mobile search button opens search', so ? 'PASS' : 'FAIL');
    await mp.goto(BASE + '/articles/', { waitUntil: 'networkidle' });
    await mp.click('[data-filter-toggle]'); const fo = await mp.$eval('.kb-filters', e => e.classList.contains('is-open'));
    await mp.screenshot({ path: OUT + '/features/mobile-filters.png' });
    R('mobile filter panel toggle', fo ? 'PASS' : 'FAIL');
  } catch (e) { R('mobile', 'FAIL', e.message.slice(0, 160)); }
  // 鍵盤焦點
  try {
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' }); await pg.keyboard.press('Tab');
    const skip = await pg.evaluate(() => document.activeElement.className);
    await pg.keyboard.press('Tab'); await pg.keyboard.press('Tab');
    const ow = await pg.evaluate(() => getComputedStyle(document.activeElement).outlineStyle);
    await pg.screenshot({ path: OUT + '/features/focus-ring.png', clip: { x: 0, y: 0, width: 900, height: 80 } });
    R('keyboard: skip link first + visible focus ring', skip === 'skip' && ow !== 'none' ? 'PASS' : 'FAIL', 'first=' + skip + ' outline=' + ow);
  } catch (e) { R('focus', 'FAIL', e.message); }
  // reduced motion
  try {
    const rm = await b.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
    const rp = await rm.newPage(); await rp.goto(BASE + '/', { waitUntil: 'networkidle' });
    const anim = await rp.$eval('.st-ok', e => getComputedStyle(e).opacity);
    R('prefers-reduced-motion: flow shows static completed state', anim === '1' ? 'PASS' : 'FAIL', 'st-ok opacity=' + anim);
  } catch (e) { R('reduced motion', 'FAIL', e.message); }
  await b.close();
  fs.writeFileSync(OUT + '/qa-results.json', JSON.stringify(results, null, 1));
  const fails = results.filter(r => r.status !== 'PASS');
  console.log('TOTAL', results.length, 'PASS', results.length - fails.length, 'FAIL', fails.length);
  fails.forEach(f => console.log(f.status, f.name, f.detail));
  results.filter(r => !/^overflow|^console/.test(r.name)).forEach(r => console.log(r.status, r.name, r.detail));
})();
