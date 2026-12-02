import { chromium } from 'playwright';
import { readFile, realpath } from 'node:fs/promises';
import { resolve, extname, sep } from 'node:path';

const root=await realpath('/site');
const origin='http://studio.invalid';
const types={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.webp':'image/webp','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.woff2':'font/woff2'};
const report={version:1,passed:false,checks:[],errors:[],missing:[],blocked:[]};
const browser=await chromium.launch({headless:true,args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
try {
  for(const [device,width,height] of [['desktop',1440,900],['mobile',390,844]]) {
    const errors=[],missing=[],blocked=[];
    const context=await browser.newContext({viewport:{width,height},reducedMotion:'reduce',serviceWorkers:'block'});
    await context.route('**/*',async route=>{
      try {
        const url=new URL(route.request().url());
        if(url.origin!==origin){blocked.push(url.origin);return route.abort();}
        const relative=decodeURIComponent(url.pathname).replace(/^\/+/,'')||'index.html';
        const path=await realpath(resolve(root,relative));
        if(!path.startsWith(root+sep))return route.abort();
        await route.fulfill({status:200,contentType:types[extname(path)]||'application/octet-stream',body:await readFile(path)});
      } catch { missing.push(route.request().url().slice(0,200)); await route.fulfill({status:404,body:'Not found'}).catch(()=>{}); }
    });
    const page=await context.newPage();
    page.on('pageerror',error=>errors.push(String(error).slice(0,400)));
    await page.goto(origin+'/',{waitUntil:'load',timeout:30000});
    // CinemaModel initializes Three/WebGL and GLTF asynchronously. A fixed
    // 500ms snapshot turns a healthy slow load into a false failure. Wait for
    // the observable terminal state, while still keeping the preflight bounded.
    let modelReadinessTimedOut=false;
    try {
      await page.waitForFunction(()=>[...document.querySelectorAll('[data-tn-model]')]
        .every(node=>node.dataset.tnModelState && node.dataset.tnModelState!=='loading'),null,{timeout:15000});
    } catch {
      modelReadinessTimedOut=true;
    }
    const actual=await page.evaluate(()=>{
      const root=document.scrollingElement;
      const nav=document.querySelector('header[data-tn-header] nav');
      const sections=[...document.querySelectorAll('[data-tn-section]')];
      const scene=[...document.querySelectorAll('[data-tn-section]')].map(section=>({section:section.dataset.tnSection,carousel:!!section.querySelector('[data-tn-carousel]'),story:!!section.querySelector('[data-tn-story]')}));
      return {bodyText:(document.body.innerText||'').trim().length,overflow:Math.max(0,root.scrollWidth-root.clientWidth),footer:!!document.querySelector('footer[data-tn-footer]'),nav:!!nav,sections:sections.length,scene,models:[...document.querySelectorAll('[data-tn-model]')].map(n=>n.dataset.tnModelState||'loading')};
    });
    const checks={rendered:actual.bodyText>80,noHorizontalOverflow:actual.overflow<=2,noJsErrors:errors.length===0,noMissingAssets:missing.length===0,noExternalRequests:blocked.length===0,footer:actual.footer,navigation:actual.nav,sections:actual.sections>=5,modelsReady:!modelReadinessTimedOut&&actual.models.every(state=>state==='ready'||state==='fallback')};
    report.checks.push({device,checks,actual,errors,missing,blocked,diagnostics:Object.entries(checks).filter(([,ok])=>!ok).map(([check])=>({code:'PREFLIGHT_'+check.toUpperCase(),device,expected:true,actual:checks[check],viewport:{width,height},reason:'Fast browser preflight condition failed'}))});
    await context.close();
  }
  report.passed=report.checks.length===2&&report.checks.every(row=>Object.values(row.checks).every(Boolean));
} catch(error){report.errors.push(String(error).slice(0,700));}
finally {await browser.close().catch(()=>{});}
await (await import('node:fs/promises')).writeFile('/report/preflight.json',JSON.stringify(report,null,2));
console.log(JSON.stringify({passed:report.passed,checks:report.checks.map(row=>({device:row.device,failed:Object.keys(row.checks).filter(key=>!row.checks[key])}))}));
if(!report.passed)process.exitCode=1;
