// Phase 4 Final 精修前後截圖：BASE=.. OUT=.. node p4fshot.js
const { chromium } = require('playwright-core');
const fs = require('fs');
const BASE = process.env.BASE, OUT = process.env.OUT; fs.mkdirSync(OUT, { recursive: true });
(async () => {
  const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  for (const theme of ['light', 'dark']) {
    for (const w of [1440, 390]) {
      const ctx = await b.newContext({ viewport: { width: w, height: w > 600 ? 1000 : 844 }, colorScheme: theme, deviceScaleFactor: 1, reducedMotion: 'reduce' });
      const pg = await ctx.newPage(); await pg.goto(BASE + '/services/', { waitUntil: 'networkidle' }); await pg.waitForTimeout(300);
      await pg.screenshot({ path: OUT + '/services-hero-' + w + '-' + theme + '.png' });
      if (w === 390) {
        await pg.goto(BASE + '/', { waitUntil: 'networkidle' });
        await pg.click('.hdr [data-search-open]'); await pg.waitForTimeout(300);
        await pg.screenshot({ path: OUT + '/search-390-empty-' + theme + '.png' });
        await pg.fill('#sd-q', '發票'); await pg.waitForTimeout(400);
        await pg.screenshot({ path: OUT + '/search-390-text-' + theme + '.png' });
        await pg.locator('.sd-head, .sd-input').first().screenshot({ path: OUT + '/search-390-text-bar-' + theme + '.png' });
      }
      await ctx.close();
    }
  }
  await b.close(); console.log('ok');
})();
