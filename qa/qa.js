
// 自動化 QA：6 個寬度 × 5 頁 × 淺/深色，截圖 + 溢出/console/連結/功能測試
const { chromium } = require('playwright-core');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:8797';
const OUT = process.env.OUT || '/workspace/einvoice-redesign/shots/after';
const PAGES = { home: '/', articles: '/articles/', article: '/articles/ecpay-einvoice-api-tutorial/', article2: '/articles/ecpay-checkmacvalue-guide/', services: '/services/', about: '/about/' };
const WIDTHS = [1920, 1440, 1280, 1024, 768, 390, 320];
// 等待搜尋索引載入並完成渲染（避免固定毫秒等待在正式站網路較慢時誤判）
const sdWait = async (p) => {
  await p.waitForFunction(() => performance.getEntriesByType('resource').some(e => e.name.includes('/assets/search.json') && e.responseEnd > 0), null, { timeout: 10000 });
  await p.waitForFunction(() => { const q = document.getElementById('sd-q'), l = document.getElementById('sd-list'); return !q.value || (l && l.children.length > 0); }, null, { timeout: 5000 });
  await p.waitForTimeout(80);
};
const results = []; const R = (name, status, detail) => { results.push({ name, status, detail: detail || '' }); };
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME || process.env.EDGE || '/usr/bin/google-chrome', args: ['--no-sandbox'] });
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
    await pg.fill('#sd-q', 'CheckMacValue'); await sdWait(pg);
    const n = await pg.$$eval('.sd-item', x => x.length); const marks = await pg.$$eval('.sd-item mark', x => x.length);
    fs.mkdirSync(OUT + '/features', { recursive: true }); await pg.screenshot({ path: OUT + '/features/cmdk-search.png' });
    await pg.keyboard.press('ArrowDown'); await Promise.all([pg.waitForURL(u => /^\/articles\/[^/]+\/$/.test(new URL(u).pathname), { timeout: 10000 }), pg.keyboard.press('Enter')]); await pg.waitForLoadState('load'); await pg.waitForTimeout(150);
    const url = pg.url();
    R('Ctrl+K search: opens, results highlight, arrow+Enter navigates', n > 0 && marks > 0 && url.includes('/articles/') ? 'PASS' : 'FAIL', n + ' results, ' + marks + ' marks, went to ' + url.replace(BASE, ''));
    await pg.keyboard.press('Meta+K'); const metaOpen = await pg.waitForSelector('#search:not([hidden])', { timeout: 3000 }).then(() => true, () => false);
    await pg.keyboard.press('Escape'); const closed = await pg.waitForSelector('#search[hidden]', { state: 'attached', timeout: 3000 }).then(() => true, () => false);
    R('Cmd+K opens / Esc closes', metaOpen && closed ? 'PASS' : 'FAIL');
    await pg.keyboard.press('Control+K'); await pg.fill('#sd-q', 'zzzz不存在'); await sdWait(pg);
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
    // Windows 剪貼簿可能把 \n 正規成 \r\n；比對前統一換行，不降低內容正確性要求
    const norm = s => String(s).replace(/\r\n/g, '\n').replace(/\r/g, '\n');
    R('code copy button copies exact code + success feedback', norm(clip) === norm(expected) && label === '已複製' && toast ? 'PASS' : 'FAIL', 'len ' + clip.length + '/' + expected.length + ' label=' + label);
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
    const paymentUrls = await pg.$$eval('.kb-grid .acard', x => x.filter(e => !e.hidden).map(e => e.querySelector('a').getAttribute('href')).sort());
    const expectedPaymentUrls = ['/articles/ecpay-checkmacvalue-guide/', '/articles/newebpay-mpg-tutorial/', '/articles/woocommerce-ecpay-faq/'];
    const pressed = await pg.$eval('.fchip[data-value=payment]', e => e.getAttribute('aria-pressed'));
    await pg.screenshot({ path: OUT + '/features/list-filter-payment.png' });
    R('article list filters (topic/lang), search, empty state, URL param preset', nLog === 1 && u1.includes('topic=logistics') && nPhp === 1 && nQ >= 1 && empty && nPay === 3 && JSON.stringify(paymentUrls) === JSON.stringify(expectedPaymentUrls) && pressed === 'true' ? 'PASS' : 'FAIL',
      'all(no filter, excl featured)=' + all + ' logistics=' + nLog + ' php=' + nPhp + ' q折讓=' + nQ + ' payment=' + nPay + ' urls=' + paymentUrls.join(','));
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
    await mp.fill('#sd-q', '發票'); await sdWait(mp);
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
  // ---- Phase 2：Hero API 流程順序（前置事件未完成時，後續節點／連線不得進入處理中或完成）
  const ORDER = ['shop', 'pay', 'paid', 'hook', 'inv', 'log'];
  for (const w of [1440, 390]) {
    try {
      const ctx = await b.newContext({ viewport: { width: w, height: w < 700 ? 844 : 900 } });
      const pg = await ctx.newPage(); await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
      const res = await pg.evaluate(async (ORDER) => {
        const fig = document.querySelector('[data-flow]');
        const svg = [...fig.querySelectorAll('.fx-svg')].find(s => s.getClientRects().length);
        const edges = [...svg.querySelectorAll('[data-edge]')].map(g => ({ g, from: g.dataset.from, to: g.dataset.to }));
        const node = id => svg.querySelector('[data-node="' + id + '"]').dataset.state;
        const allIdle = () => [...svg.querySelectorAll('[data-node]')].every(n => n.dataset.state === 'idle'); const w0 = performance.now(); while (!allIdle() && performance.now() - w0 < 15000) await new Promise(r => setTimeout(r, 15));
        const viol = [], firstDone = {}, sawIdle = {}, seen = { idle: 0, active: 0, done: 0 }, t0 = performance.now(); let samples = 0, particles = 0;
        while (performance.now() - t0 < 12500) {
          const t = Math.round(performance.now() - t0); samples++;
          for (const e of edges) {
            const es = e.g.dataset.state, fs = node(e.from), ts = node(e.to);
            if (es !== 'idle' && fs !== 'done') viol.push(t + 'ms edge ' + e.from + '>' + e.to + '=' + es + ' but ' + e.from + '=' + fs);
            if (ts !== 'idle' && es !== 'done') viol.push(t + 'ms node ' + e.to + '=' + ts + ' but edge ' + e.from + '>' + e.to + '=' + es);
          }
          for (const id of ORDER) { const s = node(id); seen[s]++; if (s === 'idle') sawIdle[id] = 1; if (s === 'done' && sawIdle[id] && firstDone[id] === undefined) firstDone[id] = t; }
          particles = Math.max(particles, svg.querySelectorAll('.fx-pt').length);
          await new Promise(r => setTimeout(r, 50));
        }
        return { viol: viol.slice(0, 5), nviol: viol.length, samples, seen, firstDone, particles, mode: fig.dataset.flowMode };
      }, ORDER);
      const fd = res.firstDone, mono = ORDER.every((id, i) => fd[id] !== undefined && (i === 0 || fd[id] >= fd[ORDER[Math.min(i - 1, 3)]]));
      R('hero flow order ' + w + ': no downstream node/edge active or done before upstream (' + res.samples + ' samples)', res.nviol === 0 ? 'PASS' : 'FAIL', res.viol.join(' | '));
      R('hero flow ' + w + ': animates through idle→active→done in event order, particles move', res.mode === 'animated' && res.seen.idle && res.seen.active && mono && res.particles > 0 ? 'PASS' : 'FAIL', JSON.stringify(res.firstDone) + ' particles=' + res.particles);
      await ctx.close();
    } catch (e) { R('hero flow order ' + w, 'FAIL', e.message.slice(0, 160)); }
  }
  // reduced motion：靜態完成狀態、沒有粒子、沒有脈衝
  try {
    const rm = await b.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
    const rp = await rm.newPage(); await rp.goto(BASE + '/', { waitUntil: 'networkidle' }); await rp.waitForTimeout(3000);
    const st = await rp.evaluate(() => ({ mode: document.querySelector('[data-flow]').dataset.flowMode, states: [...document.querySelectorAll('.fx-d [data-node]')].map(n => n.dataset.state), pts: document.querySelectorAll('.fx-pt').length, label: document.querySelector('.fx .badge-demo').textContent }));
    R('prefers-reduced-motion: flow static, all steps completed, no particles, 示意 label', st.mode === 'static' && st.states.every(s => s === 'done') && st.pts === 0 && /示意/.test(st.label) ? 'PASS' : 'FAIL', JSON.stringify(st));
  } catch (e) { R('reduced motion', 'FAIL', e.message); }
  // P0 版面比例 / P2 品牌訊息 / P4 CTA
  try {
    const out = {};
    for (const [w, theme] of [[1920, 'light'], [1440, 'light'], [1280, 'light'], [1440, 'dark']]) {
      const ctx = await b.newContext({ viewport: { width: w, height: 900 }, colorScheme: theme }); const pg = await ctx.newPage();
      await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
      out[w + theme] = await pg.evaluate(() => {
        const r = s => document.querySelector(s).getBoundingClientRect(), cs = s => getComputedStyle(document.querySelector(s));
        const inner = el => { const c = getComputedStyle(el); return el.getBoundingClientRect().left + parseFloat(c.paddingLeft); };
        return { wrapW: Math.round(r('.hero-grid').width), wrapL: Math.round(inner(document.querySelector('.hero-grid'))), hdrL: Math.round(inner(document.querySelector('.hdr-in'))), kbL: Math.round(inner(document.querySelector('.sec-kb .wrap'))),
          h1: parseFloat(cs('.hero h1').fontSize), nav: parseFloat(cs('.nav a').fontSize), sub: parseFloat(cs('.hero-sub').fontSize), logo: Math.round(r('.logo').width),
          btnBg: cs('.hero-cta-card.is-primary').backgroundColor, btnFg: cs('.hero-cta-card.is-primary').color, hdrBtn: cs('.hdr .btn-primary') ? cs('.hdr .btn-primary').backgroundColor : '',
          feats: [...document.querySelectorAll('.hero-feats b')].map(x => x.textContent), featTxt: document.querySelector('.hero-feats').textContent,
          h1Text: document.querySelector('.hero h1').textContent, subText: document.querySelector('.hero-sub').textContent,
          articleCount: (document.querySelector('.hero-cta a[href="/articles/"] small') || {}).textContent || '' };
      });
      await ctx.close();
    }
    const L = out['1440light'], X = out['1920light'], D = out['1440dark'];
    R('P0 desktop container widened + nav/hero/sections share one left edge (1920/1440/1280)', X.wrapW >= 1280 && [X, L, out['1280light']].every(o => Math.abs(o.wrapL - o.hdrL) <= 1 && Math.abs(o.kbL - o.hdrL) <= 1) ? 'PASS' : 'FAIL', JSON.stringify([X, L, out['1280light']].map(o => [o.wrapW, o.hdrL, o.wrapL, o.kbL])));
    R('P0 type scale: hero h1 48-60px, nav 14-16px, subtitle 16-18.5px, logo enlarged', [X, L].every(o => o.h1 >= 48 && o.h1 <= 60 && o.nav >= 14 && o.nav <= 16 && o.sub >= 16 && o.sub <= 18.5 && o.logo >= 32) ? 'PASS' : 'FAIL', 'h1 ' + X.h1 + '/' + L.h1 + ' nav ' + L.nav + ' sub ' + L.sub + ' logo ' + L.logo);
    R('P2 hero: article card shows dynamic count; title/subtitle have no stats; 3 features 實作導向/多語言範例/測試與上線 with real languages', /\d+\s*篇/.test(L.articleCount) && !/\d/.test(L.h1Text) && !/\d/.test(L.subText) && L.feats.join() === '實作導向,多語言範例,測試與上線' && /Node\.js/.test(L.featTxt) && /Python/.test(L.featTxt) && /PHP/.test(L.featTxt) ? 'PASS' : 'FAIL', L.feats.join() + ' count=' + L.articleCount);
    R('P4 primary CTA: light #0F766E/white, dark #14B8A6/dark text, header CTA same', L.btnBg === 'rgb(15, 118, 110)' && L.btnFg === 'rgb(255, 255, 255)' && D.btnBg === 'rgb(20, 184, 166)' && D.btnFg === 'rgb(4, 47, 46)' && L.hdrBtn === L.btnBg ? 'PASS' : 'FAIL', [L.btnBg, L.btnFg, D.btnBg, D.btnFg, L.hdrBtn].join(' '));
    try {
      const mctx = await b.newContext({ viewport: { width: 390, height: 844 } }); const mp2 = await mctx.newPage();
      await mp2.goto(BASE + '/', { waitUntil: 'networkidle' });
      const mob = await mp2.evaluate(() => {
        const cards = [...document.querySelectorAll('.hero-cta a.hero-cta-card')].map(a => { const r = a.getBoundingClientRect(); return { href: a.getAttribute('href'), h: Math.round(r.height), w: Math.round(r.width), bottom: Math.round(r.bottom) }; });
        const h1 = document.querySelector('.hero h1'); const lines = h1.innerText.split('\n').map(s => s.trim()).filter(Boolean);
        const flow = document.querySelector('[data-flow]'); const flowTop = flow ? Math.round(flow.getBoundingClientRect().top) : 9999;
        return { cards, lines, flowTop, h1Size: parseFloat(getComputedStyle(h1).fontSize), overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1 };
      });
      R('R1 mobile CTA hrefs and >=44px targets', mob.cards.length === 3 && mob.cards[0].href === '/tools/' && mob.cards[1].href === '/articles/' && mob.cards[2].href === '/services/' && mob.cards.every(c => c.h >= 44 && c.w >= 44) ? 'PASS' : 'FAIL', JSON.stringify(mob.cards));
      R('R1 390 first screen: two-line title, CTAs visible, flow top <=650, no overflow', mob.lines.length === 2 && mob.cards.every(c => c.bottom <= 844) && mob.flowTop <= 650 && !mob.overflow && mob.h1Size >= 30 && mob.h1Size <= 32 ? 'PASS' : 'FAIL', JSON.stringify(mob));
      await mctx.close();
    } catch (e) { R('R1 mobile hero checks', 'FAIL', e.message.slice(0, 160)); }
    const ctx = await b.newContext({ viewport: { width: 1920, height: 900 } }); const pg = await ctx.newPage();
    await pg.goto(BASE + '/articles/ecpay-einvoice-api-tutorial/', { waitUntil: 'networkidle' });
    const pw = await pg.evaluate(() => { const c = document.querySelector('.content'); const p = c.querySelector('p'); return { w: Math.round(c.getBoundingClientRect().width), fs: parseFloat(getComputedStyle(p).fontSize), ch: Math.round(c.getBoundingClientRect().width / parseFloat(getComputedStyle(p).fontSize)) }; });
    R('article prose keeps a readable measure at 1920 (<= 46 CJK chars/line)', pw.ch <= 46 ? 'PASS' : 'FAIL', JSON.stringify(pw));
    await ctx.close();
  } catch (e) { R('P0/P2/P4 checks', 'FAIL', e.message.slice(0, 200)); }
  // P3：插圖分類差異（每個主題用不同色調）
  try {
    const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } }); const pg = await ctx.newPage();
    await pg.goto(BASE + '/articles/', { waitUntil: 'networkidle' });
    const tones = await pg.evaluate(() => [...document.querySelectorAll('.cover-svg')].map(s => [s.getAttribute('class').split(' ')[1], getComputedStyle(s).getPropertyValue('--a').trim()]));
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    const bt = await pg.evaluate(() => [...document.querySelectorAll('.bt')].map(t => getComputedStyle(t.querySelector('.bt-ic')).color));
    const uniq = new Set(tones.map(t => t[1])), uniqBt = new Set(bt);
    R('P3 topic illustrations: distinct accent per topic (list covers + 6 bento tiles)', uniq.size >= 3 && uniqBt.size === 6 ? 'PASS' : 'FAIL', JSON.stringify(tones) + ' bento=' + uniqBt.size);
    await ctx.close();
  } catch (e) { R('P3 tones', 'FAIL', e.message); }
  // P6：WCAG AA 對比（實際 DOM：每個可見文字元素的顏色 vs 實際背景色）
  for (const theme of ['light', 'dark']) {
    try {
      const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: theme }); const bad = []; let n = 0;
      for (const p of ['/', '/articles/', '/articles/ecpay-einvoice-api-tutorial/', '/services/', '/about/']) {
        const pg = await ctx.newPage(); await pg.goto(BASE + p, { waitUntil: 'networkidle' });
        const r = await pg.evaluate(() => {
          const parse = c => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const v = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return [v[0], v[1], v[2], v.length > 3 ? v[3] : 1]; };
          const lum = c => { const f = x => { x /= 255; return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
          const blend = (top, bot) => [0, 1, 2].map(i => top[i] * top[3] + bot[i] * (1 - top[3])).concat(1);
          const bgOf = el => { const stack = []; for (let e = el; e; e = e.parentElement) { const ecs = getComputedStyle(e); let c = parse(ecs.backgroundColor); if ((!c || c[3] === 0) && /gradient/.test(ecs.backgroundImage) && !/radial/.test(ecs.backgroundImage.split('),')[0])) { const g = parse(ecs.backgroundImage); if (g) c = g; } if (c && c[3] > 0) { stack.push(c); if (c[3] >= 1) break; } } let base = [255, 255, 255, 1]; if (!stack.length || stack[stack.length - 1][3] < 1) base = parse(getComputedStyle(document.body).backgroundColor); for (let i = stack.length - 1; i >= 0; i--) base = blend(stack[i], base); return base; };
          const out = []; let n = 0;
          document.querySelectorAll('body *').forEach(el => {
            if (el.closest('svg,.sd,[hidden],.sr-only,.skip,pre,.drawer:not(.is-open) .drawer-hd')) return;
            const own = [...el.childNodes].some(c => c.nodeType === 3 && c.textContent.trim()); if (!own) return;
            const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) return;
            const r = el.getBoundingClientRect(); if (!r.width || !r.height) return;
            const fg = parse(cs.color); if (!fg) return; const bg = bgOf(el); const f = fg[3] < 1 ? blend(fg, bg) : fg;
            const L1 = lum(f), L2 = lum(bg), ratio = (Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05);
            const size = parseFloat(cs.fontSize), large = size >= 24 || (size >= 18.66 && +cs.fontWeight >= 700); n++;
            if (ratio < (large ? 3 : 4.5)) out.push((el.className && typeof el.className === 'string' ? '.' + el.className.split(' ')[0] : el.tagName) + ' "' + el.textContent.trim().slice(0, 14) + '" ' + ratio.toFixed(2));
          });
          return { n, out };
        });
        n += r.n; r.out.forEach(x => bad.push(p + ' ' + x)); await pg.close();
      }
      R('P6 WCAG AA text contrast (' + theme + ', ' + n + ' text elements on 5 pages)', bad.length ? 'FAIL' : 'PASS', bad.slice(0, 8).join(' | '));
      await ctx.close();
    } catch (e) { R('contrast ' + theme, 'FAIL', e.message.slice(0, 160)); }
  }
  await b.close();
  if (process.env.FORCE_FAIL_PROBE === '1') {
    R('FORCE_FAIL_PROBE', 'FAIL', 'intentional probe — must force non-zero exit');
  }
  fs.writeFileSync(OUT + '/qa-results.json', JSON.stringify(results, null, 1));
  const fails = results.filter(r => r.status === 'FAIL');
  const partial = results.filter(r => r.status === 'PARTIAL');
  const notTested = results.filter(r => r.status === 'NOT_TESTED');
  const pass = results.filter(r => r.status === 'PASS');
  console.log('SUITE qa.js');
  console.log('TOTAL', results.length, 'PASS', pass.length, 'FAIL', fails.length, 'PARTIAL', partial.length, 'NOT_TESTED', notTested.length);
  fails.forEach(f => console.log(f.status, f.name, f.detail));
  results.filter(r => !/^overflow|^console/.test(r.name)).forEach(r => console.log(r.status, r.name, r.detail));
  // FAIL 必須非零；PARTIAL／NOT_TESTED 不視為整體通過失敗（由報告揭露）
  process.exit(fails.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
