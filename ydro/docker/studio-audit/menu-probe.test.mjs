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
