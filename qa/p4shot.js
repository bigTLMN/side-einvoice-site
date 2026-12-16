// 完整截圖：BASE=.. OUT=.. node p4shot.js   （DPR 1 = 100% 縮放；reduced motion 讓 Hero 流程停在完整狀態）
const { chromium } = require('playwright-core');
const fs = require('fs');
const BASE = process.env.BASE, OUT = process.env.OUT;
const PAGES = [['home', '/'], ['articles', '/articles/'], ['cat-einvoice', '/articles/?topic=einvoice'], ['cat-payment', '/articles/?topic=payment'], ['cat-logistics', '/articles/?topic=logistics'], ['cat-security', '/articles/?topic=security'], ['cat-webhook', '/articles/?topic=webhook'], ['cat-debug', '/articles/?topic=debug'],
  ['article-ecpay-einvoice-api-tutorial', '/articles/ecpay-einvoice-api-tutorial/'], ['article-ecpay-checkmacvalue-guide', '/articles/ecpay-checkmacvalue-guide/'], ['article-self-hosted-site-einvoice-guide', '/articles/self-hosted-site-einvoice-guide/'], ['article-woocommerce-ecpay-faq', '/articles/woocommerce-ecpay-faq/'], ['services', '/services/'], ['about', '/about/']];
const DEV = (process.env.DEV || 'desktop,mobile').split(',');
(async () => {
  const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const index = [];
  for (const dev of DEV) for (const theme of ['light', 'dark']) {
    const vp = dev === 'desktop' ? { width: 1440, height: 1000 } : { width: 390, height: 844 };
    const ctx = await b.newContext({ viewport: vp, colorScheme: theme, deviceScaleFactor: 1, reducedMotion: 'reduce' });
    const dir = OUT + '/' + dev; fs.mkdirSync(dir, { recursive: true });
    const shot = async (pg, name, full, desc) => { const f = dir + '/' + name + '_' + theme + (full ? '_full' : '_fold') + '.png'; await pg.screenshot({ path: f, fullPage: full }); index.push([dev, theme, name, full ? 'full' : 'fold', vp.width + 'x' + vp.height, desc]); };
    for (const [n, p] of PAGES) {
      const pg = await ctx.newPage(); await pg.goto(BASE + p, { waitUntil: 'networkidle' });
      await pg.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 500) { scrollTo(0, y); await new Promise(r => setTimeout(r, 30)); } scrollTo(0, 0); });
      await pg.waitForTimeout(400);
      await shot(pg, n, false, p); await shot(pg, n, true, p);
      await pg.close();
    }
    const pg = await ctx.newPage();
    await pg.goto(BASE + '/', { waitUntil: 'networkidle' }); await pg.keyboard.press('Control+K'); await pg.fill('#sd-q', '發票'); await pg.waitForTimeout(350);
    await shot(pg, 'state-search-發票', false, 'Ctrl+K 搜尋「發票」');
    await pg.keyboard.press('Escape');
    if (dev === 'mobile') { await pg.click('[data-menu-toggle]'); await pg.waitForTimeout(250); await shot(pg, 'state-mobile-menu', false, '手機選單展開'); await pg.click('[data-menu-toggle]'); }
    await pg.goto(BASE + '/articles/', { waitUntil: 'networkidle' });
    if (await pg.$('[data-view="list"]')) { await pg.click('[data-view="list"]'); await pg.waitForTimeout(200); await shot(pg, 'state-articles-list-mode', true, '文章列表：緊湊列表模式'); await pg.click('[data-view="card"]'); }
    if (await pg.$('[data-inq]')) {} 
    await pg.goto(BASE + '/services/', { waitUntil: 'networkidle' });
    if (await pg.$('[data-inq]')) { await pg.check('input[value="WordPress / WooCommerce"]'); await pg.check('input[value="電子發票串接"]'); await pg.check('input[value="金流支付串接"]'); await pg.check('input[value="串接中遇到問題"]'); await pg.fill('#inq-note', '付款後訂單狀態沒有更新'); await pg.locator('#contact').scrollIntoViewIfNeeded(); await pg.waitForTimeout(200); await shot(pg, 'state-services-inquiry-generator', false, '串接需求產生器（已勾選示例）'); }
    if (dev === 'mobile') { await pg.goto(BASE + '/', { waitUntil: 'networkidle' }); const t = await pg.$('[data-fx-code-toggle]'); if (t) { await t.click(); await pg.locator('.fx').scrollIntoViewIfNeeded(); await pg.waitForTimeout(200); await shot(pg, 'state-home-flow-code-expanded', false, '首頁流程：展開 Request / Response'); } }
    await ctx.close();
  }
  fs.writeFileSync(OUT + '/index.json', JSON.stringify(index, null, 1));
  await b.close(); console.log('shots', index.length);
})();
