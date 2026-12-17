// Phase 4 互動與可及性驗收：BASE=.. OUT=.. node p4qa.js
const { chromium } = require('playwright-core');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:8801';
const OUT = process.env.OUT || '/workspace/einvoice-redesign/shots/p4/after/p4qa.json';
const SHOTS = process.env.SHOTS || '/workspace/einvoice-redesign/shots/p4/after/features';
// 等待搜尋索引載入並完成渲染（避免固定毫秒等待在正式站網路較慢時誤判）
const sdWait = async (p) => {
  await p.waitForFunction(() => performance.getEntriesByType('resource').some(e => e.name.includes('/assets/search.json') && e.responseEnd > 0), null, { timeout: 10000 });
  await p.waitForFunction(() => { const q = document.getElementById('sd-q'), l = document.getElementById('sd-list'); return !q.value || (l && l.children.length > 0); }, null, { timeout: 5000 });
  await p.waitForTimeout(80);
};
fs.mkdirSync(SHOTS, { recursive: true });
const results = [];
const R = (name, ok, detail) => { const st = ok === 'PARTIAL' ? 'PARTIAL' : ok ? 'PASS' : 'FAIL'; results.push({ name, status: st, detail: detail || '' }); console.log(st, name, detail || ''); };
const A1 = '/articles/ecpay-einvoice-api-tutorial/', A2 = '/articles/ecpay-checkmacvalue-guide/';
async function T(name, fn) { try { await fn(); } catch (e) { R(name, false, 'error: ' + e.message.split('\n')[0].slice(0, 200)); } }
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const mk = async (w, opts = {}) => { const ctx = await b.newContext(Object.assign({ viewport: { width: w, height: w < 700 ? 844 : 900 }, deviceScaleFactor: 1, permissions: ['clipboard-read', 'clipboard-write'] }, opts)); const pg = await ctx.newPage(); const errs = []; pg.on('pageerror', e => errs.push(String(e))); pg.on('console', m => { if (m.type() === 'error') errs.push(m.text()); }); pg._errs = errs; return { ctx, pg }; };
  const index = JSON.parse(fs.readFileSync(process.env.PUB + '/assets/search.json', 'utf8'));
  const articles = index.filter(x => !x.x); // 文章無 x；topic/tool 有 x，不可套用 a.h 章節邏輯

  // ---------- 搜尋
  await T('search: open/close/clear/keyboard/focus (1440)', async () => {
    const { ctx, pg } = await mk(1440);
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    const btn = pg.locator('.hdr [data-search-open]'); await btn.focus(); await pg.keyboard.press('Enter');
    await pg.waitForSelector('#search:not([hidden])');
    const focusIn = await pg.evaluate(() => document.activeElement.id);
    await pg.fill('#sd-q', 'CheckMacValue'); await sdWait(pg);
    const info = await pg.evaluate(() => ({ groups: [...document.querySelectorAll('.sd-group')].map(g => g.firstChild.textContent), arts: document.querySelectorAll('.sd-art').length, secs: document.querySelectorAll('.sd-sec').length, marks: document.querySelectorAll('.sd-list mark').length, first: (document.querySelector('.sd-art a') || {}).getAttribute && document.querySelector('.sd-art a').getAttribute('href'), clearVisible: !document.querySelector('[data-search-clear]').hidden }));
    await pg.screenshot({ path: SHOTS + '/search-grouped-1440.png' });
    // Tab 焦點限制
    const tabSeq = []; for (let i = 0; i < 5; i++) { await pg.keyboard.press('Tab'); tabSeq.push(await pg.evaluate(() => document.activeElement.closest('.sd-panel') ? (document.activeElement.className || document.activeElement.id) : 'OUTSIDE:' + document.activeElement.tagName)); }
    await pg.focus('#sd-q');
    await pg.click('[data-search-clear]'); const afterClear = await pg.evaluate(() => ({ v: document.getElementById('sd-q').value, f: document.activeElement.id, clearHidden: document.querySelector('[data-search-clear]').hidden }));
    await pg.keyboard.press('Escape'); await pg.waitForTimeout(100);
    const closed = await pg.evaluate(() => ({ hidden: document.getElementById('search').hidden, back: document.activeElement.matches('.hdr [data-search-open]'), overflow: document.body.style.overflow }));
    await pg.keyboard.press('Control+K'); const reopen = await pg.evaluate(() => !document.getElementById('search').hidden); await pg.keyboard.press('Control+K'); const toggled = await pg.evaluate(() => document.getElementById('search').hidden);
    await pg.keyboard.press('/'); const slash = await pg.evaluate(() => !document.getElementById('search').hidden); await pg.click('.sd-backdrop', { position: { x: 5, y: 5 } }); const backdrop = await pg.evaluate(() => document.getElementById('search').hidden);
    const ok = focusIn === 'sd-q' && info.arts >= 1 && info.marks > 0 && info.first === '/articles/ecpay-checkmacvalue-guide/' && info.clearVisible && !tabSeq.some(x => String(x).startsWith('OUTSIDE')) && afterClear.v === '' && afterClear.f === 'sd-q' && afterClear.clearHidden && closed.hidden && closed.back && closed.overflow === '' && reopen && toggled && slash && backdrop;
    R('search: open/close/clear/keyboard/focus (1440)', ok, JSON.stringify({ focusIn, info, tabSeq, afterClear, closed, reopen, toggled, slash, backdrop }));
    await ctx.close();
  });
  await T('search: grouped results, section expand, ranking', async () => {
    const { ctx, pg } = await mk(1440);
    // Keyboard opening/toggling is tested independently immediately above.
    // Use the visible search button here so a lost OS/browser hotkey cannot
    // prevent any of the three independent content/ranking assertions.
    let step = 'navigate';
    try {
      await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
      step = 'open search via header button';
      await pg.locator('.hdr [data-search-open]').click();
      await pg.locator('#search:not([hidden]) #sd-q').waitFor({ state: 'visible', timeout: 10000 });
      await sdWait(pg);
      step = 'fill grouped query 發票';
      await pg.fill('#sd-q', '發票'); await sdWait(pg);
      const g = await pg.evaluate(() => { const items = [...document.querySelectorAll('#sd-list > li')]; const arts = items.filter(i => i.classList.contains('sd-art')).map(i => i.querySelector('.sd-t').textContent);
        // 每篇文章的章節數（預設最多 3 個）
        const per = []; let cur = null; items.forEach(i => { if (i.classList.contains('sd-art')) { cur = { t: i.querySelector('.sd-t').textContent.slice(0, 12), secs: 0, more: false }; per.push(cur); } else if (i.classList.contains('sd-sec') && cur) cur.secs++; else if (i.classList.contains('sd-more') && cur) cur.more = true; });
        return { arts: arts.length, uniq: new Set(arts).size, per, groups: [...document.querySelectorAll('.sd-group')].map(x => x.firstChild.textContent), cats: document.querySelectorAll('.sd-cat-item, .sd-cat').length }; });
      step = 'expand grouped section results';
      const moreBtn = pg.locator('[data-sd-more]').first(); const hadMore = await moreBtn.count();
      let expandedOk = true; if (hadMore) { const before = await pg.locator('.sd-sec').count(); await moreBtn.click(); await pg.waitForTimeout(150); const after = await pg.locator('.sd-sec').count(); expandedOk = after > before; }
      await pg.screenshot({ path: SHOTS + '/search-sections-expanded-1440.png' });
      const maxSecs = Math.max(...g.per.map(p => p.secs));
      R('search: one row per article (no repeated titles), ≤3 sections by default, expandable', g.arts === g.uniq && maxSecs <= 3 && hadMore > 0 && expandedOk && g.groups.includes('文章') && g.groups.includes('分類'), JSON.stringify(g) + ' expanded=' + expandedOk);
      const rank = async (qq) => { step = 'ranking query ' + qq; await pg.fill('#sd-q', qq); await sdWait(pg); return pg.evaluate(() => [...document.querySelectorAll('.sd-art a')].map(a => a.getAttribute('href') + '|' + (a.querySelector('.sd-tier') || {}).textContent)); };
      const r1 = await rank('CheckMacValue'), r2 = await rank('B2CInvoice'), r3 = await rank('測試參數'), r4 = await rank('鑑賞期');
      R('search ranking: exact title > API/keyword > section > body', r1[0].startsWith(A2) && /標題/.test(r1[0]) && r2[0].startsWith(A1) && /API/.test(r2[0]) && r3.length > 0 && r4.length > 0, JSON.stringify({ r1, r2, r3, r4 }));
      // 每一個原本可搜尋的章節仍可被搜尋到
      let missing = [];
      for (const a of articles) for (const [t, id] of a.h) {
        step = 'section query ' + a.u + '#' + id;
        await pg.fill('#sd-q', t); await pg.waitForTimeout(60);
        while (await pg.locator('[data-sd-more]').count()) { await pg.locator('[data-sd-more]').first().click(); await pg.waitForTimeout(30); }
        const found = await pg.evaluate(h => !!document.querySelector('.sd-list a[href="' + h + '"]'), a.u + '#' + id);
        if (!found) missing.push(a.u + '#' + id);
      }
      const total = articles.reduce((n, a) => n + a.h.length, 0);
      R('search: every indexed section still findable (' + total + ' sections)', missing.length === 0, missing.slice(0, 5).join(' '));
    } catch (error) {
      const state = await pg.evaluate(() => ({
        searchHidden: document.querySelector('#search')?.hidden,
        query: document.querySelector('#sd-q')?.value,
        active: document.activeElement?.id,
        path: location.pathname
      })).catch(() => null);
      throw new Error(step + ': ' + error.message.split('\n')[0] + ' state=' + JSON.stringify(state));
    } finally { await ctx.close(); }
  });
  await T('search: section result lands on heading', async () => {
    const { ctx, pg } = await mk(1440);
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' }); await pg.keyboard.press('Control+K');
    await pg.fill('#sd-q', 'URL encode'); await sdWait(pg);
    const target = await pg.evaluate(() => { const items = [...document.querySelectorAll('#sd-list .sd-item')]; const i = items.findIndex(x => x.classList.contains('sd-sec')); return { i, href: items[i] && items[i].querySelector('a').getAttribute('href') }; });
    for (let k = 0; k < target.i; k++) await pg.keyboard.press('ArrowDown');
    await Promise.all([pg.waitForNavigation({ waitUntil: 'networkidle' }), pg.keyboard.press('Enter')]); await pg.waitForTimeout(500);
    const pos = await pg.evaluate(() => { const id = decodeURIComponent(location.hash.slice(1)); const el = document.getElementById(id); const hh = document.querySelector('.hdr').getBoundingClientRect().bottom; return { url: location.pathname + location.hash, top: el ? Math.round(el.getBoundingClientRect().top) : null, hdr: Math.round(hh) }; });
    await pg.screenshot({ path: SHOTS + '/search-landing.png' });
    R('search: section result lands on heading (visible below sticky header)', pos.url === target.href && pos.top !== null && pos.top >= pos.hdr - 2 && pos.top < 260, JSON.stringify({ target, pos }));
    // 同頁章節：在文章頁搜尋同一篇的另一章節
    await pg.keyboard.press('Control+K'); await pg.fill('#sd-q', 'ReturnURL'); await sdWait(pg);
    const same = await pg.evaluate(p => { const a = [...document.querySelectorAll('.sd-sec a')].find(x => x.getAttribute('href').startsWith(p)); return a && a.getAttribute('href'); }, A2);
    if (same) { await pg.click('.sd-sec a[href="' + same + '"]'); await pg.waitForTimeout(600); }
    const pos2 = await pg.evaluate(() => { const el = document.getElementById(decodeURIComponent(location.hash.slice(1))); return { hash: location.hash, top: el ? Math.round(el.getBoundingClientRect().top) : null, open: !document.getElementById('search').hidden }; });
    R('search: same-page section jump closes dialog and scrolls', !!same && !pos2.open && pos2.top !== null && pos2.top >= 50 && pos2.top < 260, JSON.stringify({ same, pos2 }));
    await ctx.close();
  });
  await T('search mobile close button', async () => {
    const { ctx, pg } = await mk(390);
    await pg.goto(BASE + A1, { waitUntil: 'networkidle' });
    await pg.click('.hdr [data-search-open]'); await pg.waitForSelector('#search:not([hidden])');
    await pg.fill('#sd-q', '折讓'); await sdWait(pg);
    const btn = await pg.evaluate(() => { const b = document.querySelector('.sd-esc'); const r = b.getBoundingClientRect(); return { txt: b.innerText.trim(), w: Math.round(r.width), h: Math.round(r.height), vis: r.width > 0 }; });
    await pg.screenshot({ path: SHOTS + '/search-mobile-390.png' });
    await pg.click('.sd-esc'); const closed = await pg.evaluate(() => document.getElementById('search').hidden);
    R('search mobile: visible 「關閉」 button closes dialog', btn.txt.includes('關閉') && btn.h >= 36 && closed, JSON.stringify(btn));
    await ctx.close();
  });
  // ---------- 行動選單
  await T('mobile menu', async () => {
    const { ctx, pg } = await mk(390);
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    await pg.click('[data-menu-toggle]'); await pg.waitForTimeout(150);
    const o = await pg.evaluate(() => ({ exp: document.querySelector('[data-menu-toggle]').getAttribute('aria-expanded'), vis: !document.getElementById('mnav').hidden, focus: !!document.activeElement.closest('#mnav'), links: document.querySelectorAll('#mnav a').length }));
    await pg.screenshot({ path: SHOTS + '/mobile-menu-390.png' });
    await pg.keyboard.press('Escape'); await pg.waitForTimeout(100);
    const c = await pg.evaluate(() => ({ exp: document.querySelector('[data-menu-toggle]').getAttribute('aria-expanded'), hidden: document.getElementById('mnav').hidden, back: document.activeElement.matches('[data-menu-toggle]') }));
    await pg.click('[data-menu-toggle]'); await pg.click('[data-menu-toggle]'); const c2 = await pg.evaluate(() => document.getElementById('mnav').hidden);
    R('mobile menu: expand, focus first link, Esc/close collapses and returns focus', o.exp === 'true' && o.vis && o.focus && o.links >= 6 && c.exp === 'false' && c.hidden && c.back && c2, JSON.stringify({ o, c, c2 }));
    await ctx.close();
  });
  // ---------- 文章抽屜、Scroll Spy、Sticky
  await T('article drawers (390)', async () => {
    const { ctx, pg } = await mk(390);
    await pg.goto(BASE + A1, { waitUntil: 'networkidle' });
    await pg.click('[data-drawer="doc-nav"]'); await pg.waitForTimeout(350);
    const n1 = await pg.evaluate(() => ({ open: document.getElementById('doc-nav').classList.contains('is-open'), exp: document.querySelector('[data-drawer="doc-nav"]').getAttribute('aria-expanded'), bd: !document.querySelector('.drawer-backdrop').hidden }));
    await pg.click('#doc-nav [data-drawer-close]'); await pg.waitForTimeout(300);
    const n2 = await pg.evaluate(() => !document.getElementById('doc-nav').classList.contains('is-open'));
    await pg.click('[data-drawer="doc-toc"]'); await pg.waitForTimeout(350);
    const tocOpen = await pg.evaluate(() => document.getElementById('doc-toc').classList.contains('is-open'));
    await pg.screenshot({ path: SHOTS + '/article-toc-drawer-390.png' });
    const link = pg.locator('#doc-toc [data-toc]').nth(4); const id = await link.getAttribute('data-toc'); await link.click(); await pg.waitForTimeout(700);
    const land = await pg.evaluate(id => ({ closed: !document.getElementById('doc-toc').classList.contains('is-open'), top: Math.round(document.getElementById(id).getBoundingClientRect().top) }), id);
    await pg.click('[data-drawer="doc-toc"]'); await pg.waitForTimeout(300); await pg.keyboard.press('Escape'); await pg.waitForTimeout(300);
    const esc = await pg.evaluate(() => !document.getElementById('doc-toc').classList.contains('is-open'));
    R('article nav / TOC drawers: open, close button, Esc, TOC link locates heading', n1.open && n1.exp === 'true' && n1.bd && n2 && tocOpen && land.closed && land.top >= 50 && land.top < 300 && esc, JSON.stringify({ n1, n2, tocOpen, land, esc }));
    await ctx.close();
  });
  await T('scroll spy + sticky sidebar (1440)', async () => {
    const { ctx, pg } = await mk(1440);
    await pg.goto(BASE + A1, { waitUntil: 'networkidle' });
    const ids = await pg.$$eval('.doc-toc [data-toc]', x => x.map(a => a.getAttribute('data-toc')));
    const checks = [];
    for (const id of [ids[2], ids[5], ids[ids.length - 3]]) {
      await pg.evaluate(id => { const el = document.getElementById(id); scrollTo(0, el.getBoundingClientRect().top + scrollY - 90); }, id); await pg.waitForTimeout(350);
      checks.push(await pg.evaluate(id => ({ id, active: (document.querySelector('.doc-toc a.is-active') || {}).getAttribute ? document.querySelector('.doc-toc a.is-active').getAttribute('data-toc') : null, tocTop: Math.round(document.querySelector('.doc-toc').getBoundingClientRect().top), sideTop: Math.round(document.querySelector('.doc-side').getBoundingClientRect().top), pos: getComputedStyle(document.querySelector('.doc-toc')).position }), id));
    }
    R('Scroll Spy highlights current section', checks.every(c => c.active === c.id), JSON.stringify(checks.map(c => [c.id, c.active])));
    R('Sticky sidebars stay in viewport while scrolling', checks.every(c => c.pos === 'sticky' && c.tocTop >= 0 && c.tocTop < 140 && c.sideTop >= 0 && c.sideTop < 140), JSON.stringify(checks.map(c => [c.tocTop, c.sideTop, c.pos])));
    await ctx.close();
  });
  // ---------- 程式碼
  await T('code copy / line numbers / tabs keyboard / horizontal scroll', async () => {
    const { ctx, pg } = await mk(1440);
    await pg.goto(BASE + A2, { waitUntil: 'networkidle' });
    const md = fs.readFileSync((process.env.REPO || process.env.PUB.replace(/[\\/]public$/, '')) + '/content/articles/2026-12-16-ecpay-checkmacvalue-guide.md', 'utf8').replace(/\r\n/g, '\n');
    const blocks = [...md.matchAll(/^\x60\x60\x60(\w*)\n([\s\S]*?)^\x60\x60\x60/gm)].map(m => m[2].replace(/\n$/, ''));
    const n = await pg.locator('.code').count(); const bad = [];
    const norm = (s) => String(s || '').replace(/\r\n/g, '\n').replace(/\n$/, '');
    for (let i = 0; i < n; i++) {
      const c = pg.locator('.code').nth(i);
      await c.locator('[data-ln]').click(); // 開啟行號後再複製
      await c.locator('[data-copy]').click(); await pg.waitForTimeout(120);
      const clip = await pg.evaluate(() => navigator.clipboard.readText());
      if (norm(clip) !== norm(blocks[i])) bad.push(i + ':' + JSON.stringify(norm(clip).slice(0, 40)) + ' vs ' + JSON.stringify(norm(blocks[i]).slice(0, 40)));
    }
    R('code copy: exact original code, no line numbers (' + n + ' blocks, line numbers ON)', bad.length === 0 && n === blocks.length, bad.slice(0, 3).join(' | '));
    const lnOn = await pg.evaluate(() => document.querySelector('.code').classList.contains('show-ln'));
    R('code line-number toggle works', lnOn, '');
    await pg.goto(BASE + A1, { waitUntil: 'networkidle' });
    const tabs = await pg.locator('.code-tabs [role=tab]').count();
    if (tabs) { await pg.locator('.code-tabs [role=tab]').first().focus(); await pg.keyboard.press('ArrowRight'); const t = await pg.evaluate(() => { const ts = [...document.querySelector('.code-tabs').querySelectorAll('[role=tab]')]; return { sel: ts.findIndex(x => x.getAttribute('aria-selected') === 'true'), focus: ts.indexOf(document.activeElement), hidden: [...document.querySelector('.code-tabs').querySelectorAll('[role=tabpanel]')].map(p => p.hidden) }; }); R('code tabs: keyboard arrow switching', t.sel === 1 && t.focus === 1 && t.hidden[0] && !t.hidden[1], JSON.stringify(t)); }
    else results.push({ name: 'code tabs: keyboard arrow switching', status: 'NOT_TESTED', detail: 'no article currently contains a code tab group (CheckMacValue examples are separate H2 sections); keyboard handler implemented but nothing to exercise' }), console.log('NOT_TESTED code tabs');
    await ctx.close();
    const m = await mk(390); await m.pg.goto(BASE + A1, { waitUntil: 'networkidle' });
    const hs = await m.pg.evaluate(() => { const pres = [...document.querySelectorAll('.code pre')].filter(p => p.offsetParent); const wide = pres.filter(p => p.scrollWidth > p.clientWidth + 2); const p = wide[0]; if (p) p.scrollLeft = 120; return { n: pres.length, wide: wide.length, ox: p ? getComputedStyle(p).overflowX : '', scrolled: p ? p.scrollLeft : 0, page: document.documentElement.scrollWidth <= innerWidth }; });
    const tb = await m.pg.evaluate(() => { const ws = [...document.querySelectorAll('.table-wrap')]; const w = ws.find(x => x.scrollWidth > x.clientWidth + 2) || ws[0]; if (!w) return null; w.scrollLeft = 100; const t = w.querySelector('table'); return { n: ws.length, scrollable: ws.filter(x => x.scrollWidth > x.clientWidth + 2).length, ox: getComputedStyle(w).overflowX, tab: w.tabIndex, label: w.getAttribute('aria-label'), scrolled: w.scrollLeft, minCell: Math.min(...[...t.querySelectorAll('td')].map(td => Math.round(td.getBoundingClientRect().width))), page: document.documentElement.scrollWidth <= innerWidth }; });
    await m.pg.locator('.table-wrap').nth(1).scrollIntoViewIfNeeded(); await m.pg.screenshot({ path: SHOTS + '/table-390.png' });
    R('code horizontal scroll at 390 (pre scrolls, page does not)', hs.wide > 0 && hs.ox === 'auto' && hs.scrolled > 0 && hs.page, JSON.stringify(hs));
    R('tables readable at 390 (scroll container, keyboard focusable, page not overflowing)', tb && tb.ox === 'auto' && tb.tab === 0 && tb.page && tb.minCell >= 60, JSON.stringify(tb));
    await m.ctx.close();
  });
  // ---------- 深淺色
  await T('theme toggle + persistence', async () => {
    const { ctx, pg } = await mk(1440, { colorScheme: 'light' });
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    const t0 = await pg.evaluate(() => document.documentElement.dataset.theme);
    await pg.click('[data-theme-toggle]'); const t1 = await pg.evaluate(() => [document.documentElement.dataset.theme, localStorage.getItem('theme'), document.querySelector('[data-theme-toggle]').getAttribute('aria-pressed')]);
    await pg.goto(BASE + '/articles/', { waitUntil: 'networkidle' }); const t2 = await pg.evaluate(() => document.documentElement.dataset.theme);
    await pg.click('[data-theme-toggle]'); await pg.reload({ waitUntil: 'networkidle' }); const t3 = await pg.evaluate(() => document.documentElement.dataset.theme);
    R('theme switch persists across pages and reloads', t0 === 'light' && t1[0] === 'dark' && t1[1] === 'dark' && t1[2] === 'true' && t2 === 'dark' && t3 === 'light', JSON.stringify({ t0, t1, t2, t3 }));
    await ctx.close();
  });
  // ---------- 深層連結、分類 URL、聯繫連結
  await T('deep links + category URLs', async () => {
    const { ctx, pg } = await mk(1440);
    const deep = [];
    for (const a of articles) { const [t, id] = a.h[Math.floor(a.h.length / 2)]; await pg.goto(BASE + a.u + '#' + encodeURIComponent(id), { waitUntil: 'networkidle' }); await pg.waitForTimeout(300); deep.push(await pg.evaluate(id => { const el = document.getElementById(id); return el ? Math.round(el.getBoundingClientRect().top) : null; }, id)); }
    R('deep article links (#anchor) land below sticky header', deep.every(t => t !== null && t >= 60 && t < 220), JSON.stringify(deep));
    const cats = [];
    const ctxData = await (async () => { await pg.goto(BASE + '/articles/', { waitUntil: 'networkidle' }); return pg.evaluate(() => JSON.parse(document.getElementById('kb-ctx-data').textContent)); })();
    for (const [tid, c] of Object.entries(ctxData)) {
      await pg.goto(BASE + '/articles/?topic=' + tid, { waitUntil: 'networkidle' });
      const s = await pg.evaluate(() => ({ h1: document.getElementById('kb-h1').textContent, lead: document.getElementById('kb-lead').textContent, back: !document.querySelector('[data-kb-back]').hidden, cards: [...document.querySelectorAll('.kb-grid .acard')].filter(x => !x.hidden).length, featHidden: document.querySelector('[data-featured]').hidden, count: document.querySelector('.kb-count').textContent, pathSteps: document.querySelectorAll('#kbp-body .lp-step').length, pathHtml: document.getElementById('kbp-body').innerHTML, pathH: document.getElementById('kbp-h').textContent, canon: document.querySelector('link[rel=canonical]').href, empty: !document.querySelector('.kb-empty').hidden, emptyMsg: document.querySelector('[data-empty-msg]').textContent, title: document.title, links: [...document.querySelectorAll('#kbp-body a')].map(a => a.getAttribute('href')) }));
      cats.push(Object.assign({ tid, expectTitle: c.title, expectCount: c.count }, s));
    }
    await pg.goto(BASE + '/articles/?topic=einvoice', { waitUntil: 'networkidle' }); await pg.screenshot({ path: SHOTS + '/category-einvoice-1440.png' });
    await pg.goto(BASE + '/articles/', { waitUntil: 'networkidle' }); const gen = await pg.evaluate(() => document.querySelectorAll('#kbp-body .lp-step').length); const genHtml = await pg.evaluate(() => document.getElementById('kbp-body').innerHTML);
    const okCats = cats.every(c => c.h1 === c.expectTitle && c.back && c.cards === c.expectCount && c.featHidden && c.count === '找到 ' + c.expectCount + ' 篇' && c.canon.endsWith('/articles/') && (c.expectCount ? !c.empty && c.pathSteps > 0 && c.pathHtml !== genHtml : c.empty && /整理中/.test(c.emptyMsg)));
    R('category URLs: title, description, real count, back link, related (not identical) learning path, canonical /articles/', okCats && cats.every(c => c.lead === ctxData[c.tid].desc), JSON.stringify(cats.map(c => [c.tid, c.h1, c.cards + '/' + c.expectCount, 'path ' + c.pathSteps + '/' + gen, 'sameAsGeneric=' + (c.pathHtml === genHtml), c.count, c.back, c.featHidden, c.canon.slice(-10), c.lead === ctxData[c.tid].desc])) + ' distinctPaths=' + new Set(cats.map(x => x.pathHtml)).size);
    // 路徑連結皆有效
    const allLinks = [...new Set(cats.flatMap(c => c.links))]; const dead = [];
    for (const l of allLinks) { const u = new URL(l, BASE); await pg.goto(BASE + '/404-reset', { waitUntil: 'domcontentloaded' }); const r = await pg.goto(u.href, { waitUntil: 'domcontentloaded' }); if (!r || r.status() >= 400) dead.push(l); else if (u.hash && !(await pg.$('[id="' + decodeURIComponent(u.hash.slice(1)) + '"]'))) dead.push(l + ' (anchor)'); }
    R('category learning-path links all resolve (' + allLinks.length + ')', dead.length === 0, dead.join(' '));
    await ctx.close();
  });
  await T('CTA / Email / LINE links', async () => {
    const { ctx, pg } = await mk(1440); const out = [];
    for (const p of ['/', '/services/', '/about/', A1]) {
      await pg.goto(BASE + p, { waitUntil: 'networkidle' });
      out.push(await pg.evaluate(() => { const a = [...document.querySelectorAll('a')]; const mail = a.filter(x => x.href.startsWith('mailto:')); const line = a.filter(x => x.href.startsWith('https://line.me/')); const cta = a.filter(x => /\/services\/#contact$/.test(x.getAttribute('href') || '')); return { p: location.pathname, mail: mail.length, mailOk: mail.every(x => x.href.startsWith('mailto:yixin0279@gmail.com')), line: line.length, lineOk: line.every(x => x.href === 'https://line.me/R/ti/p/@583fspad' && x.target === '_blank' && /noopener/.test(x.rel)), cta: cta.length }; }));
    }
    await pg.goto(BASE + '/services/#contact', { waitUntil: 'networkidle' }); await pg.waitForTimeout(300); const tgt = await pg.evaluate(() => { const e = document.getElementById('contact'); return e ? Math.round(e.getBoundingClientRect().top) : null; });
    R('CTA, Email and LINE links: correct targets on home/services/about/article; /services/#contact resolves', out.every(o => o.mail >= 1 && o.mailOk && o.line >= 1 && o.lineOk) && out[0].cta >= 1 && tgt !== null && tgt < 200, JSON.stringify({ out, tgt }));
    await ctx.close();
  });
  // ---------- 鍵盤焦點
  await T('keyboard focus states', async () => {
    const res = [];
    for (const [w, p] of [[1440, '/'], [1440, '/articles/'], [1440, A2], [1440, '/services/'], [390, '/'], [390, '/services/']]) {
      const { ctx, pg } = await mk(w); await pg.goto(BASE + p, { waitUntil: 'networkidle' });
      let n = 0, none = []; const seen = new Set();
      for (let i = 0; i < 90; i++) {
        await pg.keyboard.press('Tab');
        const f = await pg.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return null; const cs = getComputedStyle(e); const vis = cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0 || (cs.boxShadow && cs.boxShadow !== 'none'); const lab = e.tagName + '.' + (typeof e.className === 'string' ? e.className.split(' ')[0] : '') + ':' + (e.textContent || e.value || '').trim().slice(0, 12); const host = e.closest('label'); const hv = host ? getComputedStyle(host) : null; const fw = e.closest('.kb-search'); const fwv = fw && getComputedStyle(fw).boxShadow !== 'none' && e.matches(':focus'); return { lab, vis: vis || fwv || !!(hv && hv.outlineStyle !== 'none' && parseFloat(hv.outlineWidth) > 0), fv: e.matches(':focus-visible') }; });
        if (!f) continue; if (seen.has(f.lab)) continue; seen.add(f.lab); n++; if (!f.vis) none.push(f.lab);
      }
      res.push({ w, p, n, none: none.slice(0, 6) }); await ctx.close();
    }
    R('keyboard focus: every tabbed element shows a visible focus indicator', res.every(r => r.none.length === 0), JSON.stringify(res));
  });
  // ---------- 動畫與 reduced-motion
  await T('hero flow animation order + reduced motion', async () => {
    const { ctx, pg } = await mk(1440, { reducedMotion: 'no-preference' });
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    const log = await pg.evaluate(() => new Promise(res => { const ev = []; const t0 = performance.now(); const nodes = ['shop', 'pay', 'paid', 'hook', 'inv', 'log']; const last = {}; const tick = () => { nodes.forEach(n => { const el = document.querySelector('.fx-d [data-node="' + n + '"]'); const s = el.getAttribute('data-state'); if (last[n] !== s) { ev.push([Math.round(performance.now() - t0), n, s]); last[n] = s; } }); if (performance.now() - t0 < 12500) requestAnimationFrame(tick); else res({ ev, mode: document.querySelector('[data-flow]').getAttribute('data-flow-mode') }); }; tick(); }));
    const firstT = (n, s) => { const e = log.ev.find(x => x[1] === n && x[2] === s && x[0] > 0); return e ? e[0] : null; };
    const seq = ['shop', 'pay', 'paid', 'hook'].map(n => [firstT(n, 'active'), firstT(n, 'done')]);
    const inv = firstT('inv', 'active'), lg = firstT('log', 'active');
    let ok = log.mode === 'animated' && seq.every(x => x[0] !== null && x[1] !== null);
    for (let i = 1; i < seq.length && ok; i++) if (!(seq[i][0] >= seq[i - 1][1])) ok = false;
    ok = ok && inv !== null && lg !== null && inv >= seq[3][1] && lg >= seq[3][1];
    R('hero flow (normal motion): 付款成功 → Webhook 驗證 → 發票開立／物流建立, never out of order', ok, JSON.stringify({ seq, inv, lg, mode: log.mode }));
    await ctx.close();
    const r2 = await mk(1440, { reducedMotion: 'reduce' }); await r2.pg.goto(BASE + '/', { waitUntil: 'networkidle' }); await r2.pg.waitForTimeout(1500);
    const st = await r2.pg.evaluate(() => ({ mode: document.querySelector('[data-flow]').getAttribute('data-flow-mode'), states: [...document.querySelectorAll('.fx-d [data-node]')].map(n => n.getAttribute('data-state')), parts: document.querySelectorAll('.fx-pt').length, anim: [...document.querySelectorAll('*')].filter(e => { const cs = getComputedStyle(e); return cs.animationName !== 'none' && parseFloat(cs.animationDuration) > 0.01; }).length, step: document.querySelector('[data-flow-step]').textContent }));
    R('prefers-reduced-motion: static completed flow, no particles, no running CSS animations', st.mode === 'static' && st.states.every(s => s === 'done') && st.parts === 0 && st.anim === 0 && /6 \/ 6/.test(st.step), JSON.stringify(st));
    await r2.ctx.close();
  });
  // ---------- 首頁手機版展開控制、Footer 收合
  await T('home mobile toggles + footer groups', async () => {
    const { ctx, pg } = await mk(390); await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    const s0 = await pg.evaluate(() => ({ code: getComputedStyle(document.querySelector('.fx-code')).display, graph: getComputedStyle(document.querySelector('.fx-m')).display, lpP: getComputedStyle(document.querySelector('.lp-home .lp-body p')).display, ftr: [...document.querySelectorAll('.ftr-col ul')].map(u => u.hidden), ftrBtn: [...document.querySelectorAll('.ftr-tg')].map(b => b.disabled) }));
    await pg.click('[data-fx-code-toggle]'); await pg.click('[data-lp-toggle]'); await pg.click('.ftr-tg >> nth=0');
    const s1 = await pg.evaluate(() => ({ code: getComputedStyle(document.querySelector('.fx-code')).display, exp: document.querySelector('[data-fx-code-toggle]').getAttribute('aria-expanded'), lpP: getComputedStyle(document.querySelector('.lp-home .lp-body p')).display, lpExp: document.querySelector('[data-lp-toggle]').getAttribute('aria-expanded'), ftr0: document.querySelectorAll('.ftr-col ul')[0].hidden, ftrExp: document.querySelector('.ftr-tg').getAttribute('aria-expanded') }));
    await pg.locator('.ftr').screenshot({ path: SHOTS + '/footer-390-expanded.png' });
    await ctx.close();
    const d = await mk(1440); await d.pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    const s2 = await d.pg.evaluate(() => ({ code: getComputedStyle(document.querySelector('.fx-code')).display, tg: getComputedStyle(document.querySelector('[data-fx-code-toggle]')).display, lpP: getComputedStyle(document.querySelector('.lp-home .lp-body p')).display, lpMore: getComputedStyle(document.querySelector('.lp-more')).display, svcProc: getComputedStyle(document.querySelector('.svc-process')).display, ftr: [...document.querySelectorAll('.ftr-col ul')].map(u => u.hidden), ftrBtn: [...document.querySelectorAll('.ftr-tg')].map(b => b.disabled) }));
    await d.ctx.close();
    R('home 390: Request/Response collapsed by default and expandable; main flow visible', s0.code === 'none' && s0.graph !== 'none' && s1.code !== 'none' && s1.exp === 'true', JSON.stringify({ s0: s0.code, s1: s1.code }));
    R('home 390: learning path summary + expand', s0.lpP === 'none' && s1.lpP !== 'none' && s1.lpExp === 'true', '');
    R('footer 390: secondary link groups collapsed and expandable; 1440: all visible, buttons inert', s0.ftr.every(x => x) && s0.ftrBtn.every(x => !x) && !s1.ftr0 && s1.ftrExp === 'true' && s2.ftr.every(x => !x) && s2.ftrBtn.every(x => x), JSON.stringify({ s0, s1, s2 }));
    R('desktop 1440 keeps full home content (flow code, full learning path, process)', s2.code !== 'none' && s2.tg === 'none' && s2.lpP !== 'none' && s2.lpMore === 'none' && s2.svcProc !== 'none', JSON.stringify(s2));
  });
  // ---------- 文章列表：檢視模式、精選不重複、排序、篩選
  await T('article list modes, featured, sort, filters', async () => {
    const { ctx, pg } = await mk(390); await pg.goto(BASE + '/articles/', { waitUntil: 'networkidle' });
    const featHref = await pg.$eval('[data-featured] a', a => a.getAttribute('href'));
    const s0 = await pg.evaluate(f => ({ visible: [...document.querySelectorAll('.kb-grid .acard')].filter(x => !x.hidden).map(x => x.querySelector('a').getAttribute('href')), total: document.querySelectorAll('.kb-grid .acard').length, count: document.querySelector('.kb-count').textContent, feat: !document.querySelector('[data-featured]').hidden }), featHref);
    const dup = s0.visible.filter(h => h === featHref).length;
    R('featured article shown once, not repeated or double-counted in list', s0.feat && dup === 0 && s0.visible.length === s0.total - 1 && s0.count === '共 ' + s0.total + ' 篇', JSON.stringify(s0));
    await pg.click('[data-view="list"]'); const v1 = await pg.evaluate(() => ({ cls: document.querySelector('.kb-results').classList.contains('is-list'), ls: localStorage.getItem('kb-view'), thumbW: Math.round(document.querySelector('.kb-grid .acard:not([hidden]) .acard-cover').getBoundingClientRect().width) }));
    await pg.screenshot({ path: SHOTS + '/list-mode-390.png' });
    await pg.reload({ waitUntil: 'networkidle' }); const v2 = await pg.evaluate(() => ({ cls: document.querySelector('.kb-results').classList.contains('is-list'), pressed: document.querySelector('[data-view="list"]').getAttribute('aria-pressed') }));
    await pg.click('[data-view="card"]'); const v3 = await pg.evaluate(() => ({ cls: document.querySelector('.kb-results').classList.contains('is-list'), ls: localStorage.getItem('kb-view'), coverW: Math.round(document.querySelector('.kb-grid .acard:not([hidden]) .acard-cover').getBoundingClientRect().width) }));
    R('card / compact list view toggle, preference remembered after reload', v1.cls && v1.ls === 'list' && v1.thumbW <= 110 && v2.cls && v2.pressed === 'true' && !v3.cls && v3.ls === 'card' && v3.coverW > 250, JSON.stringify({ v1, v2, v3 }));
    // Quick filter（手機版）
    const q = pg.locator('.kb-quick .fchip').first(); const qv = await q.getAttribute('data-value'); await q.click();
    const f1 = await pg.evaluate(() => ({ url: location.search, h1: document.getElementById('kb-h1').textContent, vis: [...document.querySelectorAll('.kb-grid .acard')].filter(x => !x.hidden).map(x => x.getAttribute('data-topics')), pressed: [...document.querySelectorAll('.fchip[aria-pressed=true]')].length, panelHidden: getComputedStyle(document.querySelector('.kb-fpanel')).display === 'none' }));
    R('mobile quick filters filter by topic (secondary filters stay in collapsed panel)', f1.url === '?topic=' + qv && f1.vis.length > 0 && f1.vis.every(t => (' ' + t + ' ').includes(' ' + qv + ' ')) && f1.pressed === 2 && f1.panelHidden, JSON.stringify(f1));
    await pg.click('[data-filter-toggle]'); const panel = await pg.evaluate(() => getComputedStyle(document.querySelector('.kb-fpanel')).display !== 'none' && document.querySelector('[data-filter-toggle]').getAttribute('aria-expanded') === 'true');
    await pg.screenshot({ path: SHOTS + '/list-filters-open-390.png' });
    R('secondary filter panel expands', panel, '');
    await pg.goto(BASE + '/articles/?sort=date', { waitUntil: 'networkidle' });
    const sd = await pg.evaluate(() => { const v = [...document.querySelectorAll('.kb-grid .acard')].map(x => x.getAttribute('data-date')); return { sorted: v.every((d, i) => i === 0 || v[i - 1] >= d), sel: document.getElementById('kb-sort').value }; });
    await pg.fill('#kb-q', 'woocommerce'); await pg.waitForTimeout(150);
    const sq = await pg.evaluate(() => ({ n: [...document.querySelectorAll('.kb-grid .acard')].filter(x => !x.hidden).length, c: document.querySelector('.kb-count').textContent, url: location.search }));
    await pg.fill('#kb-q', 'zzzz'); await pg.waitForTimeout(100); const se = await pg.evaluate(() => !document.querySelector('.kb-empty').hidden);
    R('sort by date, keyword filter, empty state', sd.sorted && sd.sel === 'date' && sq.n === 1 && sq.c === '找到 1 篇' && /q=woocommerce/.test(sq.url) && se, JSON.stringify({ sd, sq, se }));
    await ctx.close();
  });
  // ---------- 串接需求產生器
  await T('inquiry generator', async () => {
    const { ctx, pg } = await mk(1440); const reqs = [];
    await pg.goto(BASE + '/services/', { waitUntil: 'networkidle' });
    pg.on('request', r => reqs.push(r.method() + ' ' + r.url()));
    const t0 = await pg.inputValue('#inq-text');
    await pg.check('input[value="Node.js / Next.js"]'); await pg.check('input[value="電子發票串接"]'); await pg.check('input[value="金流支付串接"]'); await pg.check('input[value="已申請服務商帳號"]');
    await pg.fill('#inq-note', '想串綠界 B2C 發票與信用卡付款');
    const t1 = await pg.inputValue('#inq-text');
    await pg.check('input[value="Python"]'); await pg.uncheck('input[value="金流支付串接"]'); const t2 = await pg.inputValue('#inq-text');
    await pg.click('[data-inq-copy]'); await pg.waitForTimeout(150); const clip = await pg.evaluate(() => navigator.clipboard.readText());
    const mail = await pg.getAttribute('[data-inq-mail]', 'href');
    await pg.fill('#inq-note', 'HashKey: ejCk326UnaZWKisg'); const warn = await pg.evaluate(() => !document.querySelector('[data-inq-warn]').hidden); const t3 = await pg.inputValue('#inq-text');
    await pg.fill('#inq-note', '我的金鑰是 pwFHCqoQZGmho4w6'); const t4 = await pg.inputValue('#inq-text'); const warn2 = await pg.evaluate(() => !document.querySelector('[data-inq-warn]').hidden);
    await pg.fill('#inq-note', 'ProductServiceID 要怎麼帶'); const warn3 = await pg.evaluate(() => !document.querySelector('[data-inq-warn]').hidden);
    await pg.keyboard.press('Enter'); await pg.waitForTimeout(300);
    const formFields = await pg.evaluate(() => [...document.querySelectorAll('[data-inq] input, [data-inq] textarea')].map(e => (e.labels && e.labels[0] ? e.labels[0].textContent : e.getAttribute('aria-label') || e.name) || '').join('|'));
    await pg.locator('#contact').screenshot({ path: SHOTS + '/inquiry-generator-1440.png' });
    const okText = /尚未選擇/.test(t0) && t1.includes('網站平台：Node.js / Next.js') && t1.includes('服務需求：電子發票串接、金流支付串接') && t1.includes('目前進度：已申請服務商帳號') && t1.includes('想串綠界') && t2.includes('網站平台：Python') && t2.includes('服務需求：電子發票串接\n');
    R('generator: live text from platform / needs (multi) / stage / note', okText, JSON.stringify({ t1, t2 }).slice(0, 400));
    const norm = (s) => String(s || '').replace(/\r\n/g, '\n');
    R('generator: 複製諮詢內容 copies exact text; Email link prefilled via mailto (opens own mail app)', norm(clip) === norm(t2) && mail.startsWith('mailto:yixin0279@gmail.com?subject=') && decodeURIComponent(mail).includes('網站平台：Python'), mail.slice(0, 80));
    R('generator: secret-looking input warns and is left out of the text; normal API names not flagged', warn && !t3.includes('ejCk326UnaZWKisg') && warn2 && !t4.includes('pwFHCqoQZGmho4w6') && !warn3, JSON.stringify({ warn, warn2, warn3 }));
    // 僅略過與 BASE 完全同源、無 query／hash 的靜態 favicon GET（瀏覽器偶發重抓）
    // 不得接受其他主機、Port、協定或帶參數的路徑——其餘請求仍算失敗，不得上傳諮詢內容
    const isAllowedFaviconGet = (line) => {
      const m = String(line || '').match(/^(GET)\s+(\S+)$/i);
      if (!m) return false;
      try {
        const u = new URL(m[2]);
        const base = new URL(BASE);
        return m[1].toUpperCase() === 'GET'
          && u.origin === base.origin
          && u.pathname === '/assets/favicon.svg'
          && u.search === ''
          && u.hash === '';
      } catch (_) {
        return false;
      }
    };
    const uploadish = reqs.filter((r) => !isAllowedFaviconGet(r));
    R('generator: no network request while filling / copying / pressing Enter (nothing uploaded)', uploadish.length === 0, uploadish.join(' ') || reqs.join(' '));
    // 規則自測：逐案輸出 PASS/FAIL 與輸入（同源／外部／query／POST／其他 path／其他 port／其他協定）
    const faviconCases = [
      { id: 'same-origin-allow', input: 'GET ' + new URL('/assets/favicon.svg', BASE).href, expect: true },
      { id: 'foreign-host-deny', input: 'GET https://evil.example/assets/favicon.svg', expect: false },
      { id: 'query-deny', input: 'GET ' + new URL('/assets/favicon.svg?x=1', BASE).href, expect: false },
      { id: 'post-deny', input: 'POST ' + new URL('/assets/favicon.svg', BASE).href, expect: false },
      { id: 'other-path-deny', input: 'GET ' + new URL('/assets/other.svg', BASE).href, expect: false },
      { id: 'other-port-deny', input: 'GET ' + new URL(BASE).protocol + '//' + new URL(BASE).hostname + ':9999/assets/favicon.svg', expect: false },
      { id: 'other-scheme-deny', input: 'GET ' + (new URL(BASE).protocol === 'https:' ? 'http' : 'https') + '://' + new URL(BASE).host + '/assets/favicon.svg', expect: false },
    ];
    let faviconRuleOk = true;
    for (const c of faviconCases) {
      const got = isAllowedFaviconGet(c.input);
      const ok = got === c.expect;
      if (!ok) faviconRuleOk = false;
      R('favicon-rule:' + c.id, ok, 'input=' + c.input + ' expect=' + c.expect + ' got=' + got);
    }
    R('generator: favicon allowlist is same-origin GET /assets/favicon.svg only (no query/foreign host)', faviconRuleOk, faviconCases.map(c => c.id).join(','));
    R('generator: no field asks for API Key / HashKey / HashIV / credentials', !/API Key|HashKey|HashIV|金鑰|密碼/.test(formFields), formFields);
    await ctx.close();
  });
  // ---------- 文章頁新增區塊不改動原內容
  await T('article learn block / lang jump', async () => {
    const { ctx, pg } = await mk(1440); const out = [];
    for (const a of articles) { await pg.goto(BASE + a.u, { waitUntil: 'networkidle' }); out.push(await pg.evaluate(() => ({ url: location.pathname, n: document.querySelectorAll('.learn li').length, h: Math.round((document.querySelector('.learn') || { getBoundingClientRect: () => ({ height: 0 }) }).getBoundingClientRect().height), inContent: !!document.querySelector('.content .learn'), h1: document.querySelectorAll('h1').length, lang: [...document.querySelectorAll('.lang-jump a')].map(x => x.getAttribute('href')) }))); }
    const lj = out.find(o => o.url === A2);
    let jumpOk = false; if (lj) { await pg.goto(BASE + A2, { waitUntil: 'networkidle' }); await pg.click('.lang-jump a >> nth=1'); await pg.waitForTimeout(500); jumpOk = await pg.evaluate(() => { const e = document.getElementById(decodeURIComponent(location.hash.slice(1))); const t = e.getBoundingClientRect().top; return t > 50 && t < 220; }); }
    R('「本篇你將學會」on all 5 articles (3–4 points, outside article body, single H1)', out.length === 5 && out.every(o => o.n >= 3 && o.n <= 4 && !o.inContent && o.h1 === 1), JSON.stringify(out));
    R('CheckMacValue language jump links (Python / Node.js / PHP) reach the original sections', !!lj && lj.lang.length === 3 && jumpOk, JSON.stringify(lj));
    await ctx.close();
  });
  await b.close();
  if (process.env.FORCE_FAIL_PROBE === '1') {
    R('FORCE_FAIL_PROBE', false, 'intentional probe — must force non-zero exit');
  }
  fs.writeFileSync(OUT, JSON.stringify(results, null, 1));
  const c = s => results.filter(r => r.status === s).length;
  console.log('SUITE p4qa.js');
  console.log('TOTAL', results.length, 'PASS', c('PASS'), 'FAIL', c('FAIL'), 'PARTIAL', c('PARTIAL'), 'NOT_TESTED', c('NOT_TESTED'));
  process.exit(c('FAIL') ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
