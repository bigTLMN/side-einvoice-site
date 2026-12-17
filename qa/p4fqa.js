// Phase 4 Final 驗收測試：服務頁首屏 CTA、搜尋控制項去重、需求產生器逐欄位、不傳送不保存
// BASE=.. OUT=.. node p4fqa.js   （不會點擊 mailto / LINE 連結，只檢查 href）
const { chromium } = require('playwright-core');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:8801';
const OUT = process.env.OUT || '/workspace/einvoice-redesign/shots/p4final/p4fqa.json';
const LINE = 'https://line.me/R/ti/p/@583fspad';
const results = []; const R = (name, ok, detail) => { const s = ok === 'NOT_TESTED' ? ok : ok ? 'PASS' : 'FAIL'; results.push({ name, status: s, detail: detail || '' }); console.log(s, name, detail || ''); };
const sdWait = async (p) => {
  await p.waitForFunction(() => performance.getEntriesByType('resource').some(e => e.name.includes('/assets/search.json') && e.responseEnd > 0), null, { timeout: 10000 });
  await p.waitForFunction(() => { const q = document.getElementById('sd-q'), l = document.getElementById('sd-list'); return !q.value || (l && l.children.length > 0); }, null, { timeout: 5000 });
  await p.waitForTimeout(80);
};
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const mk = async (w, theme = 'light') => { const ctx = await b.newContext({ viewport: { width: w, height: w > 600 ? 1000 : 844 }, colorScheme: theme, reducedMotion: 'reduce' }); const pg = await ctx.newPage(); const errs = []; pg.on('pageerror', e => errs.push(e.message)); pg.on('console', m => { if (m.type() === 'error') errs.push(m.text()); }); return { ctx, pg, errs }; };
  // A. 服務頁首屏 CTA
  for (const w of [1440, 390, 320]) {
    const { ctx, pg, errs } = await mk(w);
    await pg.goto(BASE + '/services/', { waitUntil: 'networkidle' });
    const info = await pg.evaluate(() => {
      const acts = [...document.querySelectorAll('.page-hero .actions a')].map(a => { const r = a.getBoundingClientRect(); return { t: a.textContent.trim(), h: a.getAttribute('href'), cls: a.className, bottom: Math.round(r.bottom), w: Math.round(r.width), hgt: Math.round(r.height) }; });
      return { acts, vh: innerHeight, forms: document.querySelectorAll('[data-inq]').length, inqForms: document.querySelectorAll('.inq-form').length, target: !!document.querySelector('#inq-builder[data-inq]'), cm: !!document.getElementById('contact-methods'), pr: !!document.getElementById('process') };
    });
    const p = info.acts[0] || {};
    const okHero = p.t === '建立我的串接需求' && p.h === '#inq-builder' && /btn-primary/.test(p.cls) && p.bottom <= info.vh && p.hgt >= 40 && info.acts.some(a => a.t === '直接聯絡' && a.h === '#contact-methods' && /btn-ghost/.test(a.cls)) && info.acts.some(a => a.t === '看合作流程' && a.h === '#process') && info.forms === 1 && info.inqForms === 1 && info.target && info.cm && info.pr;
    R('A services first screen ' + w + ': primary 「建立我的串接需求」 visible above fold → #inq-builder; secondary 直接聯絡 / 看合作流程 kept; still one generator form', okHero, JSON.stringify(info));
    if (!(await pg.$('.page-hero a[href="#inq-builder"]'))) { R('A CTA click ' + w + ': CTA missing', false, ''); await ctx.close(); continue; }
    await pg.click('.page-hero a[href="#inq-builder"]'); await pg.waitForTimeout(700);
    const land = await pg.evaluate(() => { const g = document.getElementById('inq-builder').getBoundingClientRect(); const h = document.querySelector('.hdr').offsetHeight; return { top: Math.round(g.top), hdr: h, hash: location.hash }; });
    await pg.keyboard.press('Tab'); const tabIn = await pg.evaluate(() => { const a = document.activeElement; return { inside: !!a.closest('#inq-builder'), tag: a.tagName, type: a.type || '', name: a.name || '' }; });
    R('A CTA click ' + w + ': lands on the generator below the sticky header; next Tab goes into the generator', land.hash === '#inq-builder' && land.top >= land.hdr && land.top <= land.hdr + 160 && tabIn.inside, JSON.stringify({ land, tabIn }));
    for (const [sel, id] of [['.page-hero a[href="#contact-methods"]', 'contact-methods'], ['.page-hero a[href="#process"]', 'process']]) {
      await pg.evaluate(() => scrollTo(0, 0)); await pg.waitForTimeout(150); await pg.click(sel); await pg.waitForTimeout(600);
      const t = await pg.evaluate((id) => Math.round(document.getElementById(id).getBoundingClientRect().top), id);
      R('A secondary entry ' + w + ' → #' + id + ' lands in view', t >= 0 && t < 260, 'top=' + t);
    }
    R('A no console errors on services ' + w, errs.length === 0, errs.join(' | '));
    await ctx.close();
  }
  // B. 搜尋控制項
  for (const [w, theme] of [[390, 'light'], [390, 'dark'], [320, 'light'], [1440, 'light']]) {
    const { ctx, pg, errs } = await mk(w, theme);
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    const opener = '.hdr [data-search-open]';
    await pg.click(opener); await pg.waitForSelector('#search:not([hidden])');
    const ctl = async () => pg.evaluate(() => {
      const vis = e => { if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
      const head = document.querySelector('.sd-input');
      const btns = [...head.querySelectorAll('button')].filter(vis).map(x => ({ label: x.getAttribute('aria-label'), text: x.innerText.trim(), svgX: x.querySelectorAll('svg').length, w: Math.round(x.getBoundingClientRect().width), h: Math.round(x.getBoundingClientRect().height) }));
      return { btns, xIcons: [...head.querySelectorAll('button svg')].filter(vis).length, focus: document.activeElement.id };
    });
    const empty = await ctl();
    R('B search ' + w + ' ' + theme + ' empty: only the close control shown (no clear X), focus in field', empty.btns.length === 1 && empty.btns[0].label === '關閉搜尋' && empty.xIcons === 0 && empty.focus === 'sd-q', JSON.stringify(empty));
    await pg.fill('#sd-q', '發票'); await sdWait(pg);
    const typed = await ctl();
    const clear = typed.btns.find(x => x.label === '清除搜尋文字'), close = typed.btns.find(x => x.label === '關閉搜尋');
    const okTyped = typed.btns.length === 2 && clear && close && typed.xIcons === 1 && clear.svgX === 1 && close.svgX === 0 && (w > 640 ? close.text === 'Esc' : close.text === '關閉') && (w > 640 || (clear.w >= 40 && clear.h >= 40 && close.h >= 40));
    R('B search ' + w + ' ' + theme + ' with text: exactly one X (清除搜尋文字) + distinct close (' + (w > 640 ? 'Esc' : '關閉') + ' text, no X); touch targets ≥40px on mobile', okTyped, JSON.stringify(typed));
    // 原生 type=search 的取消鈕：點輸入框最右側內緣，文字不應被清掉
    const box = await pg.locator('#sd-q').boundingBox();
    await pg.mouse.click(box.x + box.width - 9, box.y + box.height / 2); await pg.waitForTimeout(150);
    const afterEdge = await pg.inputValue('#sd-q');
    R('B search ' + w + ' ' + theme + ': no native browser cancel (×) inside the field', afterEdge === '發票', 'value after clicking right edge="' + afterEdge + '"');
    // Tab 順序：輸入框 → 清除 → 關閉 → 回到輸入框
    await pg.focus('#sd-q'); const seq = [];
    for (let i = 0; i < 3; i++) { await pg.keyboard.press('Tab'); seq.push(await pg.evaluate(() => document.activeElement.getAttribute('aria-label') || document.activeElement.id)); }
    R('B search ' + w + ': keyboard Tab cycles field → 清除 → 關閉 → field', JSON.stringify(seq) === JSON.stringify(['清除搜尋文字', '關閉搜尋', 'sd-q']), JSON.stringify(seq));
    // 清除：只清文字、保持開啟、焦點回輸入框；Enter/Space 也可操作
    await pg.focus('[data-search-clear]'); await pg.keyboard.press('Enter'); await pg.waitForTimeout(150);
    const ac = await pg.evaluate(() => ({ v: document.getElementById('sd-q').value, open: !document.getElementById('search').hidden, f: document.activeElement.id, clearHidden: document.querySelector('[data-search-clear]').hidden }));
    R('B search ' + w + ': 清除 (keyboard Enter) empties text only, dialog stays open, focus back in field, clear hides', ac.v === '' && ac.open && ac.f === 'sd-q' && ac.clearHidden, JSON.stringify(ac));
    // 關閉：關閉視窗並把焦點還給開啟按鈕
    await pg.fill('#sd-q', 'API'); await sdWait(pg);
    await pg.click('button[data-search-close]'); await pg.waitForTimeout(150);
    const cl = await pg.evaluate((s) => ({ hidden: document.getElementById('search').hidden, back: document.activeElement.matches(s), overflow: document.body.style.overflow }), opener);
    R('B search ' + w + ': 關閉 closes dialog, focus restored to the opener, page scroll unlocked', cl.hidden && cl.back && cl.overflow === '', JSON.stringify(cl));
    await pg.click(opener); await pg.waitForSelector('#search:not([hidden])'); await pg.keyboard.press('Escape'); await pg.waitForTimeout(150);
    const esc = await pg.evaluate((s) => ({ hidden: document.getElementById('search').hidden, back: document.activeElement.matches(s) }), opener);
    R('B search ' + w + ': Esc closes and restores focus', esc.hidden && esc.back, JSON.stringify(esc));
    R('B no console errors (search ' + w + ' ' + theme + ')', errs.length === 0, errs.join(' | '));
    await ctx.close();
  }
  // 需求產生器：逐欄位、即時更新、不保存不傳送
  {
    const { ctx, pg, errs } = await mk(390);
    const reqs = []; await pg.goto(BASE + '/services/', { waitUntil: 'networkidle' }); pg.on('request', r => reqs.push(r.method() + ' ' + r.url()));
    const fields = await pg.$$eval('[data-inq] input[type=radio], [data-inq] input[type=checkbox]', xs => xs.map(x => ({ type: x.type, name: x.name, value: x.value })));
    const bad = [];
    for (const f of fields) {
      const sel = '[data-inq] input[name="' + f.name + '"][value="' + f.value + '"]';
      await pg.check(sel); await pg.waitForTimeout(40);
      let t = await pg.inputValue('#inq-text'); if (!t.includes(f.value)) bad.push('check:' + f.value);
      if (f.type === 'checkbox') { await pg.uncheck(sel); await pg.waitForTimeout(40); t = await pg.inputValue('#inq-text'); if (t.includes(f.value)) bad.push('uncheck:' + f.value); }
    }
    R('generator: every option (' + fields.length + ' radios/checkboxes) updates the inquiry text live; unchecking removes it', fields.length >= 14 && bad.length === 0, bad.join(',') || fields.map(f => f.value).join('|'));
    const note = '測試補充：付款後訂單狀態沒有更新 QA-' + Date.now();
    await pg.check('[data-inq] input[name="need"][value="金流支付串接"]');
    await pg.fill('#inq-note', note); await pg.waitForTimeout(80);
    const txt = await pg.inputValue('#inq-text');
    R('generator: D 補充說明 typed text appears live', txt.includes(note), '');
    const mail = await pg.getAttribute('[data-inq-mail]', 'href');
    const u = new URL(mail); const body = u.searchParams.get('body') || ''; const subj = u.searchParams.get('subject') || '';
    R('generator: Email draft = mailto:yixin0279@gmail.com with subject and body equal to the preview text (href only, not opened)', u.protocol === 'mailto:' && u.pathname === 'yixin0279@gmail.com' && subj.length > 0 && body.replace(/\r\n/g, '\n') === txt.replace(/\r\n/g, '\n'), 'subject=' + subj + ' bodyLen=' + body.length + '/' + txt.length);
    const lines = await pg.$$eval('a[href^="https://line.me/"]', as => as.map(a => a.getAttribute('href') + '|' + (a.target || '') + '|' + (a.rel || '')));
    R('LINE official account entry targets ' + LINE + ' (href only, not opened)', lines.length >= 1 && lines.every(l => l.startsWith(LINE + '|')), JSON.stringify(lines));
    await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: BASE });
    await pg.click('[data-inq-copy]'); await pg.waitForTimeout(200);
    const clip = await pg.evaluate(() => navigator.clipboard.readText());
    // Windows 剪貼簿可能把 \n 正規成 \r\n；比對時與 mailto body 測試同樣先統一換行
    const norm = (s) => String(s || '').replace(/\r\n/g, '\n');
    R('generator: 複製諮詢內容 copies exactly the preview text', norm(clip) === norm(txt), 'len ' + clip.length + '/' + txt.length);
    const store = await pg.evaluate((note) => { const all = []; for (const s of [localStorage, sessionStorage]) for (let i = 0; i < s.length; i++) all.push(s.key(i) + '=' + s.getItem(s.key(i))); return { keys: all.map(x => x.split('=')[0]), hit: all.some(x => x.includes('QA-') || x.includes('補充')), cookie: document.cookie.includes('QA-') }; }, note);
    await pg.reload({ waitUntil: 'networkidle' });
    const afterReload = await pg.evaluate(() => ({ note: document.getElementById('inq-note').value, checked: document.querySelectorAll('[data-inq] input:checked').length }));
    R('generator: nothing stored (localStorage / sessionStorage / cookie) and nothing restored after reload', !store.hit && !store.cookie && afterReload.note === '', JSON.stringify({ store, afterReload }));
    const sent = reqs.filter(r => !/\/assets\/|favicon|\.png|\.svg|\.webp/.test(r) && !/GET .*\/services\/$/.test(r));
    R('generator: no network request carrying the inquiry while filling / copying', sent.length === 0 && !reqs.some(r => r.includes('QA-')), sent.join(' | '));
    R('generator: no console errors', errs.length === 0, errs.join(' | '));
    await ctx.close();
  }
  await b.close();
  if (process.env.FORCE_FAIL_PROBE === '1') {
    R('FORCE_FAIL_PROBE', false, 'intentional probe — must force non-zero exit');
  }
  fs.mkdirSync(require('path').dirname(OUT), { recursive: true }); fs.writeFileSync(OUT, JSON.stringify(results, null, 1));
  const c = s => results.filter(r => r.status === s).length;
  console.log('SUITE p4fqa.js');
  console.log('TOTAL', results.length, 'PASS', c('PASS'), 'FAIL', c('FAIL'), 'PARTIAL', c('PARTIAL'), 'NOT_TESTED', c('NOT_TESTED'));
  process.exit(c('FAIL') ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
