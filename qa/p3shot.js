const { chromium } = require('playwright-core');
const fs=require('fs');
// usage: BASE=.. OUT=.. node p3shot.js  (reduced motion for stable hero frames; DPR 1 = 100% zoom)
const BASE=process.env.BASE, OUT=process.env.OUT;
const W=[1920,1440,1280,1024,768,390,320];
(async()=>{
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 for(const theme of ['light','dark']) for(const w of W){
  const ctx=await b.newContext({viewport:{width:w,height:w<700?844:900},colorScheme:theme,deviceScaleFactor:1,reducedMotion:'reduce'});
  const pg=await ctx.newPage(); await pg.goto(BASE+'/',{waitUntil:'networkidle',timeout:60000});
  await pg.evaluate(async()=>{for(let y=0;y<document.body.scrollHeight;y+=400){scrollTo(0,y);await new Promise(r=>setTimeout(r,50));}scrollTo(0,0);});
  await pg.waitForTimeout(1200);
  const dir=OUT+'/'+theme+'/'+w; fs.mkdirSync(dir,{recursive:true});
  await pg.screenshot({path:dir+'/home.png'});
  await pg.screenshot({path:dir+'/home-full.png',fullPage:true});
  await pg.addStyleTag({content:'.hdr{visibility:hidden!important}'});
  const kb=pg.locator('.sec-kb').first(); await kb.scrollIntoViewIfNeeded(); await pg.waitForTimeout(500);
  await kb.screenshot({path:dir+'/kb.png'});
  await ctx.close(); }
 await b.close();
})();
