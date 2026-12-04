import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { probeMenu } from './menu-probe.mjs';

for (const initial of ['true', 'false']) {
  test(`menu probe leaves the next control clickable (initially ${initial})`, async () => {
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
      await page.setContent(`<style>nav {position:fixed;inset:40px 0 0;background:white} #next {position:absolute;top:80px} button[aria-expanded=false]+nav {display:none}</style>
        <button id="next" onclick="this.textContent='advanced'">Next</button>
        <button id="toggle" aria-expanded="${initial}" onclick="this.setAttribute('aria-expanded',this.getAttribute('aria-expanded')==='false')">Menu</button><nav><a href="#home">Home</a></nav>`);
      const toggle = page.locator('#toggle');
      const state = async () => ({ expanded: await toggle.getAttribute('aria-expanded'), allLinks: await page.locator('nav a').isVisible() });
      const { opened, closed } = await probeMenu(toggle, state, initial);
      assert.deepEqual(opened, { expanded: 'true', allLinks: true });
      assert.deepEqual(closed, { expanded: 'false', allLinks: false });
      await page.locator('#next').click({ timeout: 1000 });
      assert.equal(await page.locator('#next').textContent(), 'advanced');
    } finally { await browser.close(); }
  });
}


test('responsive probe rejects a static ordinary navigation on mobile',async()=>{
 const browser=await chromium.launch();
 try{
  const page=await browser.newPage({viewport:{width:390,height:844}});
  await page.setContent('<header data-tn-header><nav><a href="#home">Home</a></nav></header>');
  const {probeResponsiveMenu}=await import('./menu-probe.mjs');
  assert.equal((await probeResponsiveMenu(page)).ok,false);
 }finally{await browser.close();}
});


for(const reducedMotion of ['no-preference','reduce']){
 test('responsive probe verifies actual animation and accessible state: '+reducedMotion,async()=>{
  const browser=await chromium.launch();
  try{
   const page=await browser.newPage({viewport:{width:834,height:1112},reducedMotion});
   await page.setContent('<style>header{position:relative}button{width:44px;height:44px}nav{position:absolute;top:48px;left:0;right:0;background:white;visibility:hidden;opacity:0;pointer-events:none;transition:opacity 200ms ease,visibility 0s 200ms}nav a{display:block;padding:12px;opacity:0;transition:opacity 180ms ease}header[data-open="true"] nav{visibility:visible;opacity:1;pointer-events:auto;transition-delay:0s}header[data-open="true"] nav a{opacity:1}@media(prefers-reduced-motion:reduce){nav,nav a{transition:none!important}}</style><header data-tn-header data-open="false"><button data-tn-menu-toggle data-tn-menu-runtime="2" aria-expanded="false" aria-controls="menu"><span class="tn-menu-icon"><i></i><i></i><i></i></span></button><nav id="menu" data-tn-mobile-nav aria-hidden="true" inert><a href="#home">Home</a><a href="#about">About</a></nav></header>');
   await page.evaluate(()=>{
    const button=document.querySelector('button'),nav=document.querySelector('nav');
    button.onclick=()=>{const open=button.getAttribute('aria-expanded')!=='true';button.setAttribute('aria-expanded',String(open));nav.setAttribute('aria-hidden',String(!open));nav.inert=!open;button.parentElement.dataset.open=String(open);};
   });
   await page.waitForTimeout(300);
   const {probeResponsiveMenu}=await import('./menu-probe.mjs');
   const result=await probeResponsiveMenu(page);
   assert.equal(result.ok,true,JSON.stringify(result));
   assert.equal(await page.locator('button').getAttribute('aria-expanded'),'false');
   if(reducedMotion==='no-preference'){
    // Regression: a 350ms sample sees only a partial list. A true
    // state-based wait must accept the completed, slower transition.
    await page.addStyleTag({content:'nav{transition-duration:700ms,0s!important;transition-delay:0s,700ms}header[data-open="true"] nav{transition-delay:0s!important}nav a{transition-duration:650ms!important}nav a:nth-child(2){transition-delay:180ms!important}'});
    const slow=await probeResponsiveMenu(page);
    assert.equal(slow.ok,true,JSON.stringify(slow));
    assert.deepEqual(slow.settleTimeouts,[]);
    await page.addStyleTag({content:'nav,nav a{transition:none!important}'});
    assert.equal((await probeResponsiveMenu(page)).ok,false);
   }
  }finally{await browser.close();}
 });
}
