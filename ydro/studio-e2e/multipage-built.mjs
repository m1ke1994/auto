// Real built Vue output, served under a nested UUID-style preview path.
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {readFile,realpath,mkdir} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import {auditPages,validatePageContract} from './multipage.mjs';
const root=await realpath('/site'),reportDir='/report';
const plan=validatePageContract(JSON.parse(await readFile(resolve(root,'tn-pages-contract.json'),'utf8')));
const base='http://studio.invalid/studio-preview/fixture/';
const types={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.json':'application/json','.png':'image/png','.webp':'image/webp'};
const browser=await chromium.launch({headless:true,args:['--use-gl=angle','--use-angle=swiftshader']});
const results=[];
try{
  for(const [device,width,height] of [['desktop',1440,900],['mobile',390,844]]){
    const context=await browser.newContext({viewport:{width,height},reducedMotion:'reduce'});
    const errors=[],missing=[],blocked=[];
    let breakPage=false;
    await context.route('**/*',async r=>{
      const url=r.request().url();
      if(!url.startsWith(base)){blocked.push(url);return r.abort()}
      try{
        const file=await realpath(resolve(root,decodeURIComponent(url.slice(base.length).split(/[?#]/)[0]||'index.html')));
        if(!file.startsWith(root+sep)||(breakPage&&file.endsWith('/pricing.html')))throw Error('Missing fixture');
        return r.fulfill({status:200,body:await readFile(file),contentType:types[extname(file)]||'application/octet-stream'});
      }catch{missing.push(url);return r.fulfill({status:404,body:'Missing fixture'})}
    });
    const page=await context.newPage();
    page.on('pageerror',e=>errors.push(String(e)));
    const capture=async(p,file)=>p.screenshot({path:reportDir+'/'+file});
    const rows=await auditPages({page,root:base,pages:plan,device,capture,errors,missing,blocked,contactContract:null});
    results.push({device,rows});
    console.log(JSON.stringify({device,rows:rows.map(r=>({file:r.file,passed:r.passed,checks:r.checks,issues:r.issues,brokenLinks:r.brokenLinks}))}));
    assert.ok(rows.every(r=>r.passed),'Every real built page must pass');
    if(device==='desktop'){
      breakPage=true;
      const bad=await auditPages({page,root:base,pages:plan,device:'broken',capture:async()=>{},errors,missing,blocked,contactContract:null});
      assert.ok(bad.some(r=>r.file==='pricing.html'&&!r.passed),'Missing page cannot pass');
    }
    await context.close();
  }
  console.log('STUDIO_MULTIPAGE_BUILT_OK');
}finally{
  await browser.close();
  const {writeFile}=await import('node:fs/promises');
  await writeFile(reportDir+'/multipage-built.json',JSON.stringify(results,null,2));
}
