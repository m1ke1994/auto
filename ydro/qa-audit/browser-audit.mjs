import { chromium } from '../studio-agent-output/lumera-hero-flow/node_modules/playwright/index.mjs';
import fs from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const out = fileURLToPath(new URL('./', import.meta.url));
await fs.mkdir(out, { recursive: true });
const browser = await chromium.launch({ headless: true, executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' });
const viewports = { desktop:[1920,1080], laptop:[1366,768], tablet:[834,1112], mobile:[390,844], smallMobile:[360,800] };
const results=[];
for (const [name,[width,height]] of Object.entries(viewports)) {
  const page=await browser.newPage({ viewport:{width,height}, deviceScaleFactor:1 });
  const consoleErrors=[]; const pageErrors=[]; const failed=[];
  page.on('console', m=>{ if(m.type()==='error') consoleErrors.push(m.text()); });
  page.on('pageerror', e=>pageErrors.push(String(e))); page.on('requestfailed', r=>failed.push(`${r.url()} :: ${r.failure()?.errorText}`));
  const response=await page.goto('http://localhost:8001/studio', {waitUntil:'networkidle', timeout:30000}).catch(e=>({status:()=>0,error:String(e)}));
  await page.screenshot({path:`${out}/${name}.png`, fullPage:true});
  const metrics=await page.evaluate(()=>({title:document.title, bodyWidth:document.body.scrollWidth, viewport:innerWidth, text:document.body.innerText.slice(0,500)})).catch(e=>({error:String(e)}));
  results.push({name,status:response?.status?.() ?? 0,consoleErrors,pageErrors,failed,metrics}); await page.close();
}
await fs.writeFile(`${out}/browser-results.json`, JSON.stringify({generatedAt:new Date().toISOString(),results},null,2));
await browser.close();
console.log(JSON.stringify(results,null,2));
