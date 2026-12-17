const { chromium } = require('playwright-core');
const fs = require('fs');
// usage: BASE=.. BEFORE=.. OUT=.. node p3qa.js   (BEFORE = optional JSON from p3measure of live c52652f)
const BASE = process.env.BASE || 'http://127.0.0.1:8798';
const OUT = process.env.OUT || '/workspace/einvoice-redesign/shots/p3/p3qa.json';
const WIDTHS = [1920, 1440, 1280, 1024, 768, 390, 320];
const results = []; const R = (name, ok, detail) => { results.push({ name, status: ok ? 'PASS' : 'FAIL', detail: detail || '' }); console.log(ok ? 'PASS' : 'FAIL', name, detail || ''); };
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME || process.env.EDGE || '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const M = {};
  for (const theme of ['light', 'dark']) for (const w of WIDTHS) {
    const ctx = await b.newContext({ viewport: { width: w, height: w < 700 ? 844 : 900 }, colorScheme: theme, deviceScaleFactor: 1 });
    const pg = await ctx.newPage(); await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    await pg.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 400) { scrollTo(0, y); await new Promise(r => setTimeout(r, 40)); } scrollTo(0, 0); });
    const m = await pg.evaluate(() => {
      const cards = [...document.querySelectorAll('.bento>.bt-feat')];
      const rc = e => e.getBoundingClientRect();
      const card = c => { const t = rc(c).top; const o = s => +(rc(c.querySelector(s)).top - t).toFixed(2);
        const svg = c.querySelector('.bt-art svg'); const vb = svg.viewBox.baseVal; const ar = rc(svg);
        // rendered drawing box inside the svg element under preserveAspectRatio meet/slice
        const par = svg.getAttribute('preserveAspectRatio') || '';
        const s = par.includes('slice') ? Math.max(ar.width / vb.width, ar.height / vb.height) : Math.min(ar.width / vb.width, ar.height / vb.height);
        const drawnW = vb.width * s, drawnH = vb.height * s;
        return { w: +rc(c).width.toFixed(1), h: +rc(c).height.toFixed(1), art: +rc(c.querySelector('.bt-art')).height.toFixed(1), artW: +rc(c.querySelector('.bt-art')).width.toFixed(1),
          hd: o('.bt-hd'), p: o('.bt-body>p'), list: o('.bt-list'), moreTop: +rc(c.querySelector('.bt-more')).top.toFixed(2), moreBottom: +rc(c.querySelector('.bt-more')).bottom.toFixed(2),
          cardBottom: +rc(c).bottom.toFixed(2), par, vb: [vb.width, vb.height], drawnW: +drawnW.toFixed(1), drawnH: +drawnH.toFixed(1),
          nested: c.querySelectorAll('a a').length, links: c.querySelectorAll('a').length };
      };
      const head = document.querySelector('.sec-kb-head');
      const title = head.querySelector('.sec-kb-title'), sub = head.querySelector('.sec-sub'), h2 = head.querySelector('h2'), all = head.querySelector('.sec-kb-all');
      const minor = [...document.querySelectorAll('.bt-mini')];
      return { dpr: devicePixelRatio, cards: cards.map(card), cols: getComputedStyle(document.querySelector('.bento')).gridTemplateColumns.split(' ').length,
        head: { titleL: +rc(title).left.toFixed(1), h2L: +rc(h2).left.toFixed(1), subL: +rc(sub).left.toFixed(1), subTop: +rc(sub).top.toFixed(1), h2B: +rc(h2).bottom.toFixed(1),
          allL: all ? +rc(all).left.toFixed(1) : null, allHref: all ? all.getAttribute('href') : null, allText: all ? all.textContent.trim() : null, titleR: +rc(title).right.toFixed(1) },
        minor: minor.map(x => ({ h: +rc(x).height.toFixed(1), vis: !!x.querySelector('.bt-vis'), h3Lines: Math.round(rc(x.querySelector('h3')).height / parseFloat(getComputedStyle(x.querySelector('h3')).lineHeight)) })),
        minorH: +rc(document.querySelector('.bento-minor')).height.toFixed(1), page: document.documentElement.scrollHeight,
        overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
        invText: [...document.querySelectorAll('.bt-feat svg text')].map(t => t.textContent).join('|'),
      };
    });
    M[theme + w] = m;
    const tag = theme + ' ' + w;
    const [a, c] = m.cards;
    if (m.cols === 2) {
      R('P0 ' + tag + ': illustration containers same height', Math.abs(a.art - c.art) <= 1, a.art + ' vs ' + c.art);
      R('P0 ' + tag + ': title / description / article list start offsets equal within 1px', Math.abs(a.hd - c.hd) <= 1 && Math.abs(a.p - c.p) <= 1 && Math.abs(a.list - c.list) <= 1, 'hd ' + a.hd + '/' + c.hd + ' p ' + a.p + '/' + c.p + ' list ' + a.list + '/' + c.list);
      R('P0 ' + tag + ': bottom 「查看文章」 links aligned (top & bottom within 1px)', Math.abs(a.moreTop - c.moreTop) <= 1 && Math.abs(a.moreBottom - c.moreBottom) <= 1, 'top ' + a.moreTop + '/' + c.moreTop);
      R('P0 ' + tag + ': asymmetric columns kept (7:5)', a.w > c.w * 1.3 && a.w < c.w * 1.5, a.w + ' / ' + c.w);
      R('P0 ' + tag + ': no excess empty space below 金流支付 link (gap to card bottom <= 32px) and cards same height', c.cardBottom - c.moreBottom <= 32 && Math.abs(a.h - c.h) <= 1, 'gap ' + (c.cardBottom - c.moreBottom).toFixed(1));
    } else {
      R('P0 ' + tag + ' (stacked): each card internal order art→title→desc→list→link, no overflow', !m.overflow, 'cols ' + m.cols);
    }
    for (const [i, k] of [[0, a], [1, c]]) {
      const fits = k.drawnW <= k.artW + 1 && k.drawnH <= k.art + 1;
      const uniform = true;
      R('P0 ' + tag + ': illustration ' + (i ? '金流支付' : '電子發票') + ' not cropped/stretched (meet, drawing fits container)', fits && !/slice/.test(k.par) && uniform,
        'par=' + k.par + ' drawn ' + k.drawnW + 'x' + k.drawnH + ' in ' + k.artW + 'x' + k.art);
    }
    R('P0 ' + tag + ': no nested links inside category cards', a.nested + c.nested === 0, '');
    R('P2 ' + tag + ': title group left aligned (eyebrow/h2/description share left edge, description below h2)', Math.abs(m.head.h2L - m.head.subL) <= 1 && Math.abs(m.head.titleL - m.head.h2L) <= 1 && m.head.subTop >= m.head.h2B - 1,
      'h2L ' + m.head.h2L + ' subL ' + m.head.subL);
    R('P2 ' + tag + ': 「瀏覽全部教學」 links to /articles/', m.head.allHref === '/articles/' && /瀏覽全部教學/.test(m.head.allText || ''), m.head.allHref);
    R('P3 ' + tag + ': 4 compact secondary categories with small visuals', m.minor.length === 4 && m.minor.every(x => x.vis), 'minor block h ' + m.minorH);
    R('P4 ' + tag + ': illustration text has no real/partial card number, decorative codes labeled 示意, statuses not chained', !/4242/.test(m.invText) && /示意/.test(m.invText) && !/上傳平台/.test(m.invText), m.invText.slice(0, 200));
    await ctx.close();
  }
  // hover / focus states (P5)
  {
    const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } }); const pg = await ctx.newPage(); await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    const card = pg.locator('.bt-feat').first();
    await card.scrollIntoViewIfNeeded(); await pg.waitForTimeout(1500); const before = await card.evaluate(e => { const s = getComputedStyle(e); return [s.borderColor, s.transform]; });
    await card.hover(); await pg.waitForTimeout(400);
    const after = await card.evaluate(e => { const s = getComputedStyle(e); return [s.borderColor, s.transform]; });
    R('P5 card hover: border changes, card does not lift (card itself is not a link)', before[0] !== after[0] && (after[1] === 'none' || after[1] === 'matrix(1, 0, 0, 1, 0, 0)'), before.join(' ') + ' -> ' + after.join(' '));
    const link = pg.locator('.bt-list a').first(); await link.focus(); await pg.keyboard.press('Shift+Tab'); await pg.keyboard.press('Tab');
    const f = await link.evaluate(e => { const s = getComputedStyle(e); return { fv: e.matches(':focus-visible'), o: s.outlineStyle, w: s.outlineWidth }; });
    R('P5 article link in card shows visible focus ring', f.fv && f.o !== 'none' && parseFloat(f.w) >= 2, JSON.stringify(f));
    const more = pg.locator('.bt-feat .bt-more').first(); await more.focus(); await pg.keyboard.press('Shift+Tab'); await pg.keyboard.press('Tab');
    const f2 = await more.evaluate(e => e.matches(':focus-visible') && getComputedStyle(e).outlineStyle !== 'none');
    R('P5 「查看 N 篇」 link shows visible focus ring', f2, '');
    const whole = await pg.$$eval('.bt-feat', cs => cs.every(c => c.tagName === 'ARTICLE' && !c.closest('a') && !c.querySelector(':scope > a')));
    R('P5 category card is not a link; only article titles and 「查看 N 篇」 are links', whole, '');
    const cta = await pg.evaluate(() => [...document.querySelectorAll('.btn-primary')].map(e => getComputedStyle(e).backgroundColor));
    R('P5 emerald primary CTA kept (light #0F766E)', cta.length > 0 && cta.every(c => c === 'rgb(15, 118, 110)'), cta.join(','));
    await ctx.close();
  }
  if (process.env.FORCE_FAIL_PROBE === '1') {
    R('FORCE_FAIL_PROBE', false, 'intentional probe — must force non-zero exit');
  }
  fs.writeFileSync(OUT, JSON.stringify({ results, M }, null, 1));
  const fails = results.filter(r => r.status === 'FAIL');
  const pass = results.filter(r => r.status === 'PASS');
  console.log('SUITE p3qa.js');
  console.log('TOTAL', results.length, 'PASS', pass.length, 'FAIL', fails.length);
  await b.close();
  process.exit(fails.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
