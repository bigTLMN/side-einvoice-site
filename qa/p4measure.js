const { chromium } = require('playwright-core');
// usage: BASE=.. node p4measure.js  -> 手機版首頁高度、各區塊高度、文章列表首篇文章位置
const BASE = process.env.BASE || 'http://127.0.0.1:8801';
(async () => {
  const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const out = {};
  for (const theme of ['light', 'dark']) for (const w of [390, 320, 768, 1440]) {
    const ctx = await b.newContext({ viewport: { width: w, height: w < 700 ? 844 : 900 }, colorScheme: theme, deviceScaleFactor: 1, reducedMotion: 'reduce' });
    const pg = await ctx.newPage();
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
    const home = await pg.evaluate(() => {
      const secs = {}; document.querySelectorAll('main > *, footer').forEach((s, i) => { secs[i + ':' + (s.className || s.tagName).toString().split(' ')[0]] = Math.round(s.getBoundingClientRect().height); });
      const pv = document.querySelector('.pv'); if (pv) secs.pv = Math.round(pv.getBoundingClientRect().height);
      const hf = document.querySelector('.hero-feats'); if (hf) secs.heroFeats = Math.round(hf.getBoundingClientRect().height);
      const fx = document.querySelector('.fx'); if (fx) secs.flow = Math.round(fx.getBoundingClientRect().height);
      return { h: document.documentElement.scrollHeight, secs };
    });
    await pg.goto(BASE + '/articles/', { waitUntil: 'networkidle' });
    const list = await pg.evaluate(() => {
      const first = [...document.querySelectorAll('.kb-featured .acard, .kb-grid .acard')].find(e => e.offsetParent !== null);
      return { firstArticleTop: first ? Math.round(first.getBoundingClientRect().top + scrollY) : null, firstTitle: first ? first.querySelector('.acard-t').textContent : '', h: document.documentElement.scrollHeight };
    });
    out[theme + ' ' + w] = { home, list };
    await ctx.close();
  }
  console.log(JSON.stringify(out, null, 1));
  await b.close();
})();
