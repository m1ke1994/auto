// Real browser test of the actual staged, offline-built Vue/Tailwind fixture.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {readFile,realpath} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';

test('Tailwind build renders responsive grids and native disclosure across both pages',async()=>{
  const root=await realpath('/site'), origin='http://studio.invalid';
  const types={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css'};
  const browser=await chromium.launch();
  try{
    const context=await browser.newContext({viewport:{width:320,height:568},serviceWorkers:'block'});
    const errors=[];
    await context.route('**/*',async route=>{
      try{
        const url=new URL(route.request().url());
        if(url.origin!==origin||route.request().method()!=='GET')throw Error('External or invalid request');
        if(url.pathname==='/favicon.ico')return await route.fulfill({status:204,body:''});
        const path=await realpath(resolve(root,decodeURIComponent(url.pathname).replace(/^\/+/,'')||'index.html'));
        if(!path.startsWith(root+sep))throw Error('Path escaped build');
        await route.fulfill({status:200,contentType:types[extname(path)]||'application/octet-stream',body:await readFile(path)});
      }catch(error){errors.push(String(error));await route.abort().catch(()=>{});}
    });
    const page=await context.newPage();
    page.on('pageerror',error=>errors.push(String(error)));
    await page.goto(origin+'/',{waitUntil:'load'});
    await page.locator('article').first().waitFor({state:'visible'});
    const grid=page.locator('main .grid');
    for(const [width,height,columns] of [[320,568,1],[390,844,1],[768,1024,2],[834,1112,2],[1024,768,3],[1366,1024,3],[1440,900,3]]){
      await page.setViewportSize({width,height});
      assert.equal(await grid.evaluate(e=>getComputedStyle(e).gridTemplateColumns.split(/\s+/).length),columns);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth),0);
    }
    const disclosure=page.locator('details');
    const trigger=disclosure.locator('summary');
    const link=disclosure.getByRole('link',{name:'More'});
    assert.equal(await disclosure.evaluate(e=>e.open),false);
    await trigger.focus();
    await page.keyboard.press('Enter');
    assert.equal(await disclosure.evaluate(e=>e.open),true);
    assert.ok(await link.isVisible());
    await link.focus();
    await page.keyboard.press('Escape');
    assert.equal(await disclosure.evaluate(e=>e.open),false);
    assert.equal(await trigger.evaluate(e=>document.activeElement===e),true);
    await trigger.click();
    assert.equal(await disclosure.evaluate(e=>e.open),true);
    await page.locator('article').first().click();
    assert.equal(await disclosure.evaluate(e=>e.open),false);
    await trigger.click();
    await Promise.all([page.waitForURL('**/secondary.html'),link.click()]);
    const secondary=page.locator('main.grid');
    await secondary.waitFor({state:'visible'});
    assert.equal(await secondary.evaluate(e=>getComputedStyle(e).gridTemplateColumns.split(/\s+/).length),2);
    await page.setViewportSize({width:320,height:568});
    assert.equal(await secondary.evaluate(e=>getComputedStyle(e).gridTemplateColumns.split(/\s+/).length),1);
    // Browser UA heading margin survives: Tailwind Preflight was not loaded.
    assert.ok(await page.locator('h1').evaluate(e=>parseFloat(getComputedStyle(e).marginTop)>0));
    assert.deepEqual(errors,[]);
  }finally{await browser.close();}
});
