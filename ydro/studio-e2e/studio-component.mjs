// Real Vue Studio component + iframe bridge, mocked API, no AI calls.
import assert from 'node:assert/strict'
import {createServer} from 'node:http'
import {spawn} from 'node:child_process'
import fs from 'node:fs/promises'
import path from 'node:path'
import {chromium} from 'playwright'
const root=process.env.TN_VUE_ROOT
const report=process.env.TN_BROWSER_REPORT
const bridge=await fs.readFile(process.env.TN_BRIDGE_HTML,'utf8')
await fs.mkdir(report,{recursive:true})
const id='11111111-1111-4111-8111-111111111111'
const version='22222222-2222-4222-8222-222222222222'
const field='a'.repeat(32), secondaryField='c'.repeat(32)
const plannedPages=[{slug:'teachers',title:'Преподаватели'}]
const project={id,name:'Visual QA fixture',engine:'cinematic',generation_status:'complete',preview_version:'original',preview_path:'/studio-preview/fixture/',source_archive_available:true,pages:plannedPages,versions:[{id:version,number:1,current:true}],revisions:[],block_edits:[]}
const catalog={expected_version:version,source_fingerprint:'b'.repeat(64),fields:[{id:field,text:'Original heading',tag:'h1',section:'home',page:'home',styles:{}},{id:secondaryField,text:'Teachers heading',tag:'h1',section:'page-teachers',page:'teachers',styles:{}}],color_properties:['color','background-color'],style_choices:{'font-size':['1rem','2rem'],'font-weight':['400','700'],'text-align':['left','center']}}
const cfg={configured:true,cinematic_enabled:true,cinematic_max_cost_usd:2.5,worker:{required:true,available:true,visual_available:true,visual_style_available:true,scope_edit_available:true,multipage_available:true}}
let payload=null, creationPayload=null
const server=createServer(async(req,res)=>{
  res.setHeader('Access-Control-Allow-Origin','http://127.0.0.1:8001')
  res.setHeader('Access-Control-Allow-Methods','GET,POST,OPTIONS')
  res.setHeader('Access-Control-Allow-Headers','Content-Type,Authorization')
  if(req.method==='OPTIONS'){res.writeHead(204);res.end();return}
  const url=new URL(req.url,'http://127.0.0.1:8000')
  const json=(data,status=200)=>{res.writeHead(status,{'Content-Type':'application/json'});res.end(JSON.stringify(data))}
  if(url.pathname==='/api/studio/config/')return json(cfg)
  if(url.pathname==='/api/studio/projects/'&&req.method==='POST'){
    let body='';for await(const chunk of req)body+=chunk
    creationPayload=JSON.parse(body)
    return json(project,202)
  }
  if(url.pathname==='/api/studio/projects/')return json([project])
  if(url.pathname==='/api/studio/projects/'+id+'/')return json(project)
  if(url.pathname.endsWith('/blocks/'))return json({available:true,expected_version:version,blocks:[{id:'home',label:'Главная'}]})
  if(url.pathname.endsWith('/visual-fields/'))return json(catalog)
  if(url.pathname.endsWith('/visual-save/')&&req.method==='POST'){
    let body='';for await(const chunk of req)body+=chunk
    payload=JSON.parse(body)
    project.block_edit={id:'fixture-edit',status:'queued',stage:'queued',decision:'pending'}
    return json(project,202)
  }
  if(['/studio-preview/fixture/','/studio-preview/fixture/teachers.html'].includes(url.pathname)){
    res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Content-Security-Policy':"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors http://127.0.0.1:8001"})
    return res.end((url.pathname.endsWith('teachers.html')?'<!doctype html><h1>Teachers heading</h1>':'<!doctype html><h1>Original heading</h1><p>Unchanged copy</p>')+(url.searchParams.get('tn_edit')==='1'?bridge:''))
  }
  res.writeHead(404);res.end()
})
await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(8000,'127.0.0.1',resolve)})
let browser,vite
const testHtml=path.join(root,'__studio_test.html'),testJs=path.join(root,'__studio_test.mjs')
try{
  await fs.copyFile(process.env.TN_COMPONENT_HTML,testHtml,fs.constants.COPYFILE_EXCL)
  await fs.copyFile(process.env.TN_COMPONENT_ENTRY,testJs,fs.constants.COPYFILE_EXCL)
  vite=spawn(process.execPath,[path.join(root,'node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','8001','--strictPort','--mode','example'],{cwd:root,env:{...process.env,VITE_BACKEND_URL:'http://127.0.0.1:8000',VITE_API_URL:'http://127.0.0.1:8000/api',VITE_SITE_URL:'http://127.0.0.1:8001',VITE_PUBLIC_SITE_URL:'http://127.0.0.1:8001'},stdio:'inherit'})
  for(let i=0;i<100;i++){
    if(vite.exitCode!==null)throw new Error('Vite exited')
    try{if((await fetch('http://127.0.0.1:8001/__studio_test.html')).ok)break}catch{}
    if(i===99)throw new Error('Vite not ready')
    await new Promise(r=>setTimeout(r,200))
  }
  browser=await chromium.launch()
  const page=await browser.newPage({viewport:{width:1440,height:1000}})
  const errors=[]
  page.on('pageerror',e=>errors.push(String(e)))
  await page.goto('http://127.0.0.1:8001/__studio_test.html')
  await page.getByRole('button',{name:/Многостраничный сайт/}).click()
  await page.getByRole('button',{name:'Удалить страницу 3',exact:true}).click()
  await page.getByRole('button',{name:'Удалить страницу 2',exact:true}).click()
  await page.getByLabel('Название страницы 1',{exact:true}).fill('Преподаватели')
  await page.getByLabel('Адрес страницы 1',{exact:true}).fill('teachers')
  await page.getByLabel('Название',{exact:true}).fill('Visual QA fixture')
  const brief='Education centre with separate teachers page.\nPublic contacts: +7 (900) 123-45-67; info@school.example; working hours Mon-Fri 09:00-18:00.'
  await page.getByLabel(/Описание/).fill(brief)
  assert.equal(await page.locator('.contact-fields,[data-testid="no-contacts"],[data-testid^="contact-"]').count(),0)
  assert.equal(await page.getByRole('group',{name:'Контакты бизнеса'}).count(),0)
  assert.equal(await page.getByRole('button',{name:'Создать сайт',exact:true}).isEnabled(),true)
  await page.screenshot({path:path.join(report,'studio-multipage-create.png')})
  await page.getByRole('button',{name:'Создать сайт',exact:true}).click()
  await page.locator('#studio-project-picker').waitFor()
  assert.deepEqual(creationPayload.pages,plannedPages)
  assert.equal(creationPayload.prompt,brief)
  assert.equal(Object.hasOwn(creationPayload,'contacts'),false)
  await page.getByRole('button',{name:'Визуально',exact:true}).click()
  assert.equal(await page.locator('#studio-project-picker').inputValue(),id)
  const footer=page.locator('.inspector-footer')
  const inspector=page.locator('.project-info')
  const withinPanel=async()=>{await footer.waitFor({state:'visible'});await inspector.waitFor({state:'visible'});await page.waitForFunction(()=>{const f=document.querySelector('.inspector-footer')?.getBoundingClientRect(),p=document.querySelector('.project-info')?.getBoundingClientRect();return !!(f&&p&&f.height&&p.height&&f.top>=p.top-2&&f.bottom<=p.bottom+2)},{},{timeout:5000});const f=await footer.boundingBox(),p=await inspector.boundingBox();assert.ok(f&&p,'Save controls must remain inside inspector')}
  await withinPanel()
  const frame=page.frameLocator('iframe[title="Кинематографический предпросмотр сайта"]')
  await frame.getByRole('heading',{name:'Original heading'}).click()
  const text=page.locator('.visual-editor textarea')
  await text.fill('Text only edit')
  await frame.getByRole('heading',{name:'Text only edit'}).waitFor()
  await page.getByLabel('Размер шрифта',{exact:true}).selectOption('2rem')
  await frame.locator('h1[style*="font-size: 2rem"]').waitFor()
  const color=page.getByLabel('Цвет текста',{exact:true})
  await color.fill('#123456')
  await text.fill('Text after styling')
  await frame.getByRole('heading',{name:'Text after styling'}).waitFor()
  assert.equal(await frame.locator('h1').evaluate(el=>getComputedStyle(el).color),'rgb(18, 52, 86)')
  await page.getByLabel('Страница предпросмотра',{exact:true}).selectOption('teachers')
  await frame.getByRole('heading',{name:'Teachers heading'}).click()
  await text.fill('Teachers edited')
  await frame.getByRole('heading',{name:'Teachers edited'}).waitFor()
  assert.equal(await page.locator('.visual-editor select').first().locator('option').filter({hasText:'Original heading'}).count(),0)
  await page.getByLabel('Страница предпросмотра',{exact:true}).selectOption('home')
  await frame.getByRole('heading',{name:'Text after styling'}).waitFor()
  await page.getByLabel('Страница предпросмотра',{exact:true}).selectOption('teachers')
  await frame.getByRole('heading',{name:'Teachers edited'}).waitFor()
  await page.screenshot({path:path.join(report,'studio-multipage-secondary.png')})
  await page.getByLabel('Страница предпросмотра',{exact:true}).selectOption('home')
  await frame.getByRole('heading',{name:'Text after styling'}).waitFor()
  await withinPanel()
  await page.locator('.inspector-body').evaluate(el=>{el.scrollTop=el.scrollHeight})
  await withinPanel()
  await page.screenshot({path:path.join(report,'studio-component-desktop.png')})
  await page.getByRole('button',{name:'Развернуть',exact:true}).click()
  assert.equal(await inspector.isVisible(),false)
  await page.getByRole('button',{name:'Показать редактор',exact:true}).click()
  await withinPanel()
  await page.getByRole('button',{name:'Планшет',exact:true}).click()
  assert.equal(await page.locator('iframe').evaluate(el=>el.style.width),'834px')
  await page.getByRole('button',{name:'Телефон',exact:true}).click()
  await page.screenshot({path:path.join(report,'studio-component-mobile-preview.png')})
  await page.setViewportSize({width:980,height:720})
  await withinPanel()
  await page.screenshot({path:path.join(report,'studio-component-compact.png')})
  await page.setViewportSize({width:390,height:844})
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth+2),'Studio must not overflow on narrow screens')
  await page.screenshot({path:path.join(report,'studio-component-narrow.png'),fullPage:true})
  await page.setViewportSize({width:1440,height:1000})
  await page.getByRole('button',{name:'Сбросить',exact:true}).click()
  await frame.getByRole('heading',{name:'Original heading'}).waitFor()
  assert.equal(await frame.locator('h1').evaluate(el=>el.style.fontSize),'')
  await frame.getByRole('heading',{name:'Original heading'}).click()
  await text.fill('Save candidate')
  await page.getByLabel('Размер шрифта',{exact:true}).selectOption('2rem')
  await page.getByRole('button',{name:'Собрать версию',exact:true}).click()
  await page.waitForFunction(()=>document.querySelector('.block-live-status')?.textContent.includes('В очереди'))
  assert.deepEqual(payload,{expected_version:version,source_fingerprint:'b'.repeat(64),changes:[{id:field,text:'Save candidate',styles:{'font-size':'2rem'}}]})
  assert.deepEqual(await page.evaluate(()=>window.studioErrors),[])
  assert.deepEqual(errors,[])
  await fs.writeFile(path.join(report,'studio-component-result.json'),JSON.stringify({passed:true,tests:['Multipage creation form','page navigation','independent page drafts','Vue text','Vue reactive style transport','text after style','reset','candidate request','no uncaught errors']},null,2))
  console.log('STUDIO_COMPONENT_BROWSER_OK')
}finally{
  if(browser)await browser.close()
  if(vite)vite.kill()
  server.close()
  await fs.rm(testHtml,{force:true});await fs.rm(testJs,{force:true})
}
