const { chromium } = require('playwright-core');
(async()=>{const URL=process.argv[2];
const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
for (const w of [1920,1440,1280,1024,768,390,320]) {
 const pg=await b.newPage({viewport:{width:w,height:900}}); await pg.goto(URL,{waitUntil:'networkidle'});
 const m=await pg.evaluate(()=>{
  const cards=[...document.querySelectorAll('.bento>.bt-feat')];
  const top=c=>c.getBoundingClientRect().top;
  const off=(c,s)=>{const e=c.querySelector(s);return e?+(e.getBoundingClientRect().top-top(c)).toFixed(1):null};
  return {page:document.documentElement.scrollHeight, kb:+document.querySelector('.sec-kb').getBoundingClientRect().height.toFixed(1),
   cards:cards.map(c=>({w:+c.getBoundingClientRect().width.toFixed(1),h:+c.getBoundingClientRect().height.toFixed(1),art:+c.querySelector('.bt-art').getBoundingClientRect().height.toFixed(1),hd:off(c,'.bt-hd'),p:off(c,'.bt-body>p'),list:off(c,'.bt-list'),moreBottom:+(c.getBoundingClientRect().bottom-c.querySelector('.bt-more').getBoundingClientRect().bottom).toFixed(1),moreTop:+c.querySelector('.bt-more').getBoundingClientRect().top.toFixed(1)})),
   minor:+document.querySelector('.bento-minor').getBoundingClientRect().height.toFixed(1)};
 });
 console.log(w, JSON.stringify(m)); await pg.close(); }
await b.close();})();
