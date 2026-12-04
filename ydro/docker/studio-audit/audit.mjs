// Test only local build artifacts. Network is disabled by Docker and requests are intercepted.
import { probeMenu, probeResponsiveMenu, probeResponsiveMenuSizes } from './menu-probe.mjs';
import { offeringSectionIds, inspectSection, distinctOfferingCount } from './service-cards.mjs';
import { probeHeroPointer } from './hero-pointer-probe.mjs';
import { probeFilmActions } from './hero-actions-probe.mjs';
import { chromium } from 'playwright';
import { createCapture, finalizeAudit } from './capture.mjs';
import { validatePageContract,auditPages } from './multipage.mjs';
import { readFile, writeFile, realpath, readdir } from 'node:fs/promises';
import { resolve, extname, sep } from 'node:path';
function inspectHeroFraming(nodes){return nodes.map(n=>{
      const r=n.getBoundingClientRect();
      const bounds=(n.dataset.tnModelScreenBounds||'').split(',').map(Number);
      // Bounding-box intersections are advisory. A transparent area or deliberate
      // text overlay may be harmless; use actual screenshots for artistic judgment.
      const overlap=[];
      if(bounds.length===4&&bounds.every(Number.isFinite)){
        const [x1,y1,x2,y2]=bounds;
        const box={left:r.left+x1*r.width,right:r.left+x2*r.width,top:r.top+y1*r.height,bottom:r.top+y2*r.height};
        for(const e of document.querySelectorAll('#home h1,#home a[href="#contacts"],#home a[href="#services"]')){
          const t=e.getBoundingClientRect();
          const area=Math.max(0,Math.min(t.right,box.right)-Math.max(t.left,box.left))*Math.max(0,Math.min(t.bottom,box.bottom)-Math.max(t.top,box.top));
          if(t.width*t.height>0&&area/(t.width*t.height)>.05) overlap.push({element:e.tagName.toLowerCase(),text:e.innerText.trim().slice(0,80),boxOverlap:Number((area/(t.width*t.height)).toFixed(3))});
        }
      }
      return {projectedBoxOverlap:overlap,path:n.dataset.tnModel,role:n.dataset.tnModelRole||'primary',state:n.dataset.tnModelState,coverage:Number(n.dataset.tnModelCoverage||0),editorialScale:Number(n.dataset.tnEditorialScale||1),premium:n.dataset.tnPremiumProduct==='1'&&n.closest('#home')?.dataset.tnFilmPremium==='1',
        clipped:n.dataset.tnModelClipped==='true',width:r.width,height:r.height,viewportWidth:innerWidth,viewportHeight:innerHeight};
    
  })}
function heroFramingValid(heroFraming,name){return heroFraming.length>0&&heroFraming.every(m=>m.state==='ready'&&(m.premium?m.coverage>=.55:m.coverage/(m.editorialScale||1)>=.62)&&m.coverage<=.98&&!m.clipped&&(m.role==='accent'?(m.width>=m.viewportWidth*(name==='desktop'?.12:.25)&&m.height>=100):(m.width>=m.viewportWidth*(name==='desktop'?.32:.70)&&m.height>=m.viewportHeight*(name==='desktop'?.38:.25))))}
function heroCaptionsValid(beats,reverse,quarter,editorialFilm){
  const visible=beats.map((s,i)=>s.captions?.[i]);
  return beats.every((s,i)=>s.captions?.length===5&&s.captions.every((c,j)=>i===j
            ? c.opacity>=.95&&c.left>=0&&c.right<=s.viewportWidth&&c.top>=s.viewportHeight*.5&&c.bottom<=s.viewportHeight
            : c.opacity<=.01))&&new Set(visible.map(c=>c?.text).filter(Boolean)).size===5&&
            (editorialFilm?visible.every(c=>c&&Math.abs(c.left-visible[0].left)<=3):new Set(visible.map(c=>c&&[Math.round(c.left+c.right),Math.round(c.top)].join(','))).size>=4)&&
            reverse.captions?.every((c,i)=>Math.abs(c.opacity-quarter.captions[i].opacity)<=.05)===true
}
function describeHeroCaptions(root){
  const opacity=el=>{let alpha=1;for(let n=el;n&&n!==root.parentElement;n=n.parentElement){const s=getComputedStyle(n);if(s.visibility==='hidden'||s.display==='none')return 0;alpha*=Number(s.opacity)}return alpha};
  return {viewportWidth:innerWidth,viewportHeight:innerHeight,captions:[...root.querySelectorAll('[data-tn-film-caption]')].map(el=>{
    const {left,right,top,bottom}=el.getBoundingClientRect();
    return {text:el.textContent.trim(),opacity:opacity(el),left,right,top,bottom,fontSize:parseFloat(getComputedStyle(el).fontSize)};
  })};
}
// Only the four explicitly supported Hero defects are probed here. This
// is a repair hint, never a full quality certificate.
async function probeRepairHero(page,name){
  const root=page.locator('#home[data-tn-film-version="2"]');
  if(await root.count()!==1)throw Error('Targeted repair probe requires a pinned Hero');
  const heroFraming=await page.locator('#home [data-tn-model]').evaluateAll(inspectHeroFraming);
  const heroActions=await probeFilmActions(page,name);
  const editorialFilm=await root.getAttribute('data-tn-film-editorial')==='1';
  await page.emulateMedia({reducedMotion:'no-preference'});
  await page.mouse.move(-5,-5);
  await page.evaluate(()=>window.dispatchEvent(new Event('blur')));
  const filmSamples=[];
  for(const fraction of [0,.25,.5,.75,1,.25]){
    await page.evaluate(f=>{
      const root=document.querySelector('#home[data-tn-film-version="2"]'),r=root.getBoundingClientRect();
      window.scrollTo({top:scrollY+r.top+Math.max(0,r.height-innerHeight)*f,behavior:'instant'});
    },fraction);
    await page.waitForFunction(f=>{
      const host=document.querySelector('#home [data-tn-model-role="primary"]');
      const p=Number(host?.dataset.tnCameraProgress),target=Number(host?.dataset.tnModelTargetProgress??host?.dataset.tnCameraProgress);
      return host?.dataset.tnModelState==='ready'&&Math.abs(p-f)<=.0025&&Math.abs(p-target)<=.001;
    },fraction,{timeout:12000});
    const sample=await root.evaluate(describeHeroCaptions);
    filmSamples.push({...sample,fraction});
  }
  const beats=filmSamples.slice(0,5),quarter=beats[1],reverse=filmSamples[5];
  // Shorter caption plans retain the full audit's separate timeline contract.
  // This targeted mode is selected only when the previous five-beat check
  // actually failed; don't let dropping captions evade the check.
  const captionsOk=heroCaptionsValid(beats,reverse,quarter,editorialFilm);
  return {name,checks:{heroCTA:heroActions.cta,heroLayout:heroActions.layout,heroCaptions:captionsOk,heroFraming:heroFramingValid(heroFraming,name)},heroActions,heroFraming,filmSamples,film:{enabled:true,pinned:true,product:true}};
}
const root = await realpath('/site');
// Check rendered local raster photographs, not just filenames in an archive.
// Mobile exposes all story chapters; desktop uses a single active story image.
function inspectPhotoCoverage({ids,minimum,device}){
  const approved=new Set(ids.map(String));
  const rows=[],placeholderCarousels=[];
  function approvedPhoto(img){
    const r=img.getBoundingClientRect(),s=getComputedStyle(img);
    if(r.width<24||r.height<24||s.display==='none'||s.visibility==='hidden')return null;
    let url;
    try{url=new URL(img.currentSrc||img.src,location.href)}catch{return null}
    const id=url.pathname.match(/\/pexels-(\d+)(?:-[A-Za-z0-9_-]+)?\.webp$/)?.[1];
    if(url.origin!==location.origin||!approved.has(id)||(img.complete&&!img.naturalWidth))return null;
    return id;
  }
  // Distinct diagrams and small decorative icons are legitimate. Reject a
  // repeated large outline used in lieu of photographs across visual slides.
  function outlineFingerprint(svg){
    const r=svg.getBoundingClientRect(),s=getComputedStyle(svg);
    if(r.width<120||r.height<60||s.display==='none'||s.visibility==='hidden'||svg.closest('button,a'))return null;
    const geometry=[...svg.querySelectorAll('path,polyline,polygon,rect,circle,ellipse,line')].slice(0,40).map(n=>
      n.tagName.toLowerCase()+':'+['d','points','x','y','width','height','cx','cy','r','rx','ry','x1','y1','x2','y2','transform'].map(k=>n.getAttribute(k)||'').join(','));
    return geometry.length?geometry.join(';'):null;
  }
  for(const section of document.querySelectorAll('[data-tn-section]:not(#home)')){
    const photos=new Set(),gallery=new Set(),story=new Set();
    for(const img of section.querySelectorAll('img')){
      const id=approvedPhoto(img);
      if(!id)continue;
      photos.add(id);
      if(section.id==='gallery')gallery.add(id);
      if(img.closest('[data-tn-story]'))story.add(id);
    }
    const sectionId=section.id||section.dataset.tnSection;
    if(!['reviews','contacts'].includes(sectionId)){
      for(const [index,carousel] of [...section.querySelectorAll('[data-tn-carousel]')].entries()){
        const groups=new Map();
        const slides=[...carousel.querySelectorAll('[data-tn-slide]')];
        slides.forEach((slide,i)=>{
          if([...slide.querySelectorAll('img')].some(approvedPhoto))return;
          const fingerprints=new Set([...slide.querySelectorAll('svg')].map(outlineFingerprint).filter(Boolean));
          for(const fingerprint of fingerprints){
            if(!groups.has(fingerprint))groups.set(fingerprint,[]);
            groups.get(fingerprint).push(i+1);
          }
        });
        const repeated=[...groups.values()].filter(items=>items.length>=2);
        if(repeated.length)placeholderCarousels.push({section:sectionId,carousel:index+1,slides:[...new Set(repeated.flat())].sort((a,b)=>a-b),reason:'repeated-large-svg-without-photo'});
      }
    }
    rows.push({section:sectionId,photos:[...photos],gallery:[...gallery],story:[...story]});
  }
  const unique=k=>new Set(rows.flatMap(r=>r[k])).size;
  const actual={total:unique('photos'),gallery:unique('gallery'),story:unique('story')};
  const required={total:Math.min(device==='mobile'?minimum:4,minimum),gallery:2,story:device==='mobile'?2:1};
  return {actual,required,sections:rows,placeholderCarousels,ok:placeholderCarousels.length===0&&Object.keys(required).every(k=>actual[k]>=required[k])};
}
const origin = 'http://studio.invalid';
const types = {'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.webp':'image/webp','.png':'image/png','.jpg':'image/jpeg','.svg':'image/svg+xml','.woff2':'font/woff2','.json':'application/json','.gltf':'model/gltf+json','.glb':'model/gltf-binary','.bin':'application/octet-stream','.jpeg':'image/jpeg'};
const diagnosticOnly=process.argv.includes('--diagnostic-only')||process.argv.includes('--repair-hero');
const targetedHero=process.argv.includes('--repair-hero');
const report = { profile: process.argv[2] || 'cinema', checks: [], artistic_quality_verified: false,diagnosticOnly,targetedHero };
const modelDirs=await readdir(resolve(root,'tn-models')).catch(()=>[]);
const expectedModels=modelDirs.map(dir=>'tn-models/'+dir+'/model.gltf');
report.expectedModels=expectedModels;
const modelPlacementContract=await readFile(resolve(root,'tn-model-placement-contract.json'),'utf8').then(JSON.parse).catch(()=>null);
const photoContract=await readFile(resolve(root,'tn-photo-contract.json'),'utf8').then(JSON.parse).catch(error=>{if(error.code==='ENOENT')return null;throw error});
if(photoContract!==null&&!(photoContract.version===1&&Number.isInteger(photoContract.minimum)&&photoContract.minimum>=4&&photoContract.minimum<=12&&Array.isArray(photoContract.ids)&&photoContract.ids.length>=photoContract.minimum&&photoContract.ids.length<=12&&new Set(photoContract.ids).size===photoContract.ids.length&&photoContract.ids.every(id=>Number.isSafeInteger(id)&&id>0)))throw new Error('Invalid photography contract');
const sceneContract=await readFile(resolve(root,'tn-scene-contract.json'),'utf8').then(JSON.parse).catch(()=>null);
report.sceneEngine=sceneContract?.version||0;
const commercialContract=await readFile(resolve(root,'tn-commercial-contract.json'),'utf8').then(JSON.parse).catch(()=>null);
const commercialCore=['home','about','services','benefits','projects','gallery','reviews','contacts'];
if(commercialContract!==null){
  const ids=commercialContract.sections;
  if(commercialContract.version!==1||!Array.isArray(ids)||ids.length>16||new Set(ids).size!==ids.length||ids.some(id=>typeof id!=='string'||!/^[a-z][a-z0-9-]{0,47}$/.test(id))||!commercialCore.every(id=>ids.includes(id))||ids[0]!=='home'||ids.at(-1)!=='contacts')throw new Error('Invalid commercial section contract');
}
report.commercialContract=commercialContract?.version||0;
const carouselContract=await readFile(resolve(root,'tn-carousel-contract.json'),'utf8').then(JSON.parse).catch(()=>null);
report.carouselRuntime=carouselContract?.version||0;
const contactContract=await readFile(resolve(root,'tn-contact-contract.json'),'utf8').then(JSON.parse).catch(()=>null);
const navigationContract=await readFile(resolve(root,'tn-navigation-contract.json'),'utf8').then(JSON.parse).catch(()=>null);
report.navigationRuntime=navigationContract?.version||0;
const pageManifest=await readFile(resolve(root,'tn-pages-contract.json'),'utf8').catch(error=>{if(error.code==='ENOENT')return null;throw error});
// WebGL hero films can legitimately need several compositor retries per frame.
// Keep a finite bound, but do not exhaust it before the second device starts.
const realCapture=createCapture(report,{budgetMs:720000});
const capture=diagnosticOnly?async()=>{}:realCapture;
if(diagnosticOnly)console.log('AUDIT_DIAGNOSTIC_ONLY: '+(targetedHero?'hero':'functional')+'; screenshots deferred');
let browser;
let stage='browser launch';
try {
  if(pageManifest!==null){stage='multipage manifest';report.pagePlan=validatePageContract(JSON.parse(pageManifest));report.multipageVersion=1;}
  browser=await chromium.launch({headless:true,args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
  for (const [name,width,height,reducedMotion] of [['desktop',1440,900,'no-preference'],['mobile',390,844,'reduce']]) {
    stage=name+' browser context';
    console.log('AUDIT_DEVICE: '+name);
    const context=await browser.newContext({viewport:{width,height},reducedMotion,serviceWorkers:'block',acceptDownloads:false});
    const errors=[], blocked=[], missing=[];
    const previewPrefix='/__tn_preview__/';
    let nestedPreview=false;
    await context.route('**/*',async route=>{
      try {
        const url=new URL(route.request().url());
        if(url.origin!==origin) { blocked.push(url.origin); return await route.abort(); }
        if(route.request().method()!=='GET') return await route.abort();
        if(nestedPreview&&!url.pathname.startsWith(previewPrefix)){
          missing.push('Escaped preview prefix: '+url.pathname.slice(0,180));
          return await route.fulfill({status:404,body:'Outside preview'});
        }
        const relative=decodeURIComponent(nestedPreview?url.pathname.slice(previewPrefix.length):url.pathname).replace(/^\/+/,'') || 'index.html';
        const path=await realpath(resolve(root,relative));
        if(!path.startsWith(root+sep)) return await route.abort();
        const body=await readFile(path);
        await route.fulfill({status:200,contentType:types[extname(path)] || 'application/octet-stream',body});
      } catch { missing.push(route.request().url().slice(0,200)); await route.fulfill({status:404,body:'Not found'}).catch(()=>{}); }
    });
    const page=await context.newPage();
    page.on('pageerror',e=>errors.push(String(e).slice(0,400)));
    page.on('console',m=>{if(m.type()==='error'&&/WebGL|GL_INVALID/i.test(m.text()))errors.push(m.text().slice(0,400));});
    stage=name+' page load';
    await page.goto(origin+'/',{waitUntil:'load',timeout:30000});
    await page.waitForTimeout(1500);
    if(expectedModels.length) await page.waitForFunction(()=>{const nodes=[...document.querySelectorAll('[data-tn-model]')];return nodes.length>0&&nodes.every(n=>n.dataset.tnModelState!=='loading');},{},{timeout:30000}).catch(()=>{});
    if(targetedHero){
      stage=name+' targeted hero repair probe';
      const row=await probeRepairHero(page,name);
      if(errors.length||missing.length||blocked.length)throw Error('Targeted probe detected runtime or asset failure; full audit required');
      report.checks.push(row);
      await context.close();
      continue;
    }
    const result=await page.evaluate(()=>{
      const root=document.scrollingElement;
      const visible=e=>{if(!e)return false;const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none'&&Number(s.opacity)>0;};
      const footer=document.querySelector('footer[data-tn-footer]');
      const outsideOverflow=()=>Math.max(0,root.scrollWidth-root.clientWidth);
      return {title:document.title,bodyText:(document.body.innerText||'').trim().length,overflow:outsideOverflow(),scrollHeight:root.scrollHeight,viewport:root.clientHeight,footer:visible(footer)&&footer.innerText.trim().length>15,footerLinks:footer?.querySelectorAll('a[href]').length||0,scenes:[...document.querySelectorAll('[data-tn-scene]')].filter(visible).length,brokenImages:[...document.images].filter(i=>i.complete&&!i.naturalWidth).length};
    });
    const steps=[];
    for (const fraction of [0,.25,.5,.75,1]) {
      stage=name+' scroll '+Math.round(fraction*100)+'%';
      await page.evaluate(f=>{const r=document.scrollingElement;window.scrollTo({top:(r.scrollHeight-r.clientHeight)*f,behavior:'instant'});},fraction);
      await page.waitForTimeout(1200);
      const state=await page.evaluate(()=>{
        const r=document.scrollingElement,host=document.querySelector('#tn-landing-progress'),fill=host?.shadowRoot?.querySelector('.fill');
        const actual=r.scrollHeight>r.clientHeight?r.scrollTop/(r.scrollHeight-r.clientHeight):0;
        const rect=host?.getBoundingClientRect();
        const scale=fill?new DOMMatrixReadOnly(getComputedStyle(fill).transform).a:null;
        // Motion may be applied to a child layer (for example a parallax image)
        // or to a semantic .motion element rather than the marker itself. Sample
        // both, otherwise a real GSAP/ScrollTrigger animation is reported as
        // unchanged and incorrectly enters technical repair.
        const motionNodes=[...document.querySelectorAll('[data-tn-motion], [data-tn-motion] *, .motion')]
          .filter((e,i,n)=>n.indexOf(e)===i).slice(0,40);
        const layers=motionNodes.map(e=>{const s=getComputedStyle(e);return [s.transform,s.opacity,s.clipPath,s.filter].join('|');});
        const clipped=e=>{let n=e.parentElement;while(n){const s=getComputedStyle(n);if(s.overflowX!=='visible'||s.overflowY!=='visible')return true;n=n.parentElement;}return false;};
        const outside=[...document.querySelectorAll('body *')].filter(e=>{
          const b=e.getBoundingClientRect();
          return b.width>0&&b.height>0&&!e.closest('[data-tn-carousel-track]')&&(b.right>r.clientWidth+2||b.left< -2)&&!clipped(e);
        });
        const horizontalOverflow=Math.max(0,r.scrollWidth-r.clientWidth);
        const overflowCandidates=horizontalOverflow>2?outside.map(e=>{
          const b=e.getBoundingClientRect(),s=getComputedStyle(e);
          return {tag:e.tagName.toLowerCase(),id:e.id||'',className:typeof e.className==='string'?e.className.slice(0,100):'',left:Math.round(b.left),right:Math.round(b.right),width:Math.round(b.width),position:s.position,minWidth:s.minWidth,whiteSpace:s.whiteSpace,transform:s.transform.slice(0,120),excess:Math.round(Math.max(b.right-r.clientWidth,-b.left,0))};
        }).sort((a,b)=>b.excess-a.excess).slice(0,12):[];
        return {actual,scale,top:rect?.top??null,width:rect?.width??0,viewport:innerWidth,layers,horizontalOverflow,overflowCandidates};
      });
      const models=await page.locator('[data-tn-model]').evaluateAll(nodes=>nodes.map((n,index)=>({index,path:n.dataset.tnModel,section:n.closest('section[data-tn-section]')?.dataset.tnSection||null,state:n.dataset.tnModelState,frames:Number(n.dataset.tnFrames||0),pose:n.dataset.tnCameraPose||'',motionPose:n.dataset.tnModelMotionPose||n.dataset.tnCameraPose||'',nativeMotion:!!n.dataset.tnModelMotionPose,preset:n.dataset.tnMotionPreset||'custom',progress:Number(n.dataset.tnCameraProgress||0),canvas:!!n.querySelector('canvas')})));
      steps.push({...state,models});
      await capture(page,name+'-'+Math.round(fraction*100)+'.png');
    }
    // Visit actual content sections individually; sample-based screenshots alone
    // can miss short sections and reveal-on-scroll content.
    const required=['home','about','services','benefits','contacts'];
    const offeringIds=await page.locator('main section[id][data-tn-section]').evaluateAll(offeringSectionIds);
    const sections=[],sectionModelSamples=[],offeringRows=[];
    // The core screenshot/section contract stays fixed. Additional business
    // sections containing actual offerings get the same visibility probe.
    const planned=commercialContract?.sections||required;
    for(const id of new Set([...required,...planned,...offeringIds])){
      const isRequired=required.includes(id);
      const isPlanned=planned.includes(id)||isRequired;
      stage=name+' section '+id;
      const section=page.locator('main section[data-tn-section="'+id+'"][id="'+id+'"]');
      if(await section.count()!==1){if(isPlanned)sections.push({id,exists:false});continue;}
      await section.evaluate(e=>{
        e.scrollIntoView({block:'start',behavior:'instant'});
        if(e.hasAttribute('data-tn-hero-film')&&!matchMedia('(prefers-reduced-motion: reduce),(max-height:600px)').matches){
          const r=e.getBoundingClientRect();window.scrollTo({top:scrollY+r.top+(r.height-innerHeight)*.75,behavior:'instant'});
        }
      });
      await page.waitForTimeout(900);
      if(id==='about'&&await section.locator('[data-tn-about-metrics]').count()){
        await page.waitForFunction(()=>document.querySelector('#about [data-tn-about-metrics]')?.dataset.tnMetricState==='complete',{}, {timeout:4000}).catch(()=>{});
      }
      if(isRequired)await capture(page,name+'-section-'+id+'.png');
      if(isRequired)sectionModelSamples.push(...await page.locator('[data-tn-model]').evaluateAll(nodes=>nodes.map((n,index)=>({index,path:n.dataset.tnModel,state:n.dataset.tnModelState,frames:Number(n.dataset.tnFrames||0),pose:n.dataset.tnCameraPose||'',motionPose:n.dataset.tnModelMotionPose||n.dataset.tnCameraPose||'',nativeMotion:!!n.dataset.tnModelMotionPose,preset:n.dataset.tnMotionPreset||'custom',canvas:!!n.querySelector('canvas')}))));
      const {cardTexts,...row}=await section.evaluate(inspectSection,id);
      if(isPlanned)sections.push(row);
      if(offeringIds.includes(id))offeringRows.push({id,cardTexts,distinctCards:row.distinctCards});
    }
    const aboutMetrics=await page.evaluate(()=>{
      const root=document.querySelector('#about [data-tn-about-metrics]');
      if(!root)return {present:false,count:0,complete:false,values:[]};
      const items=[...root.querySelectorAll('[data-tn-metric]')];
      return {present:true,count:items.length,complete:root.dataset.tnMetricState==='complete',values:items.map(item=>item.dataset.tnMetricValue||'')};
    });
    await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
    await page.waitForTimeout(900);
    stage=name+' interaction checks';
    const navState=()=>page.evaluate(()=>{
      const header=document.querySelector('header[data-tn-header]');
      const visible=x=>{
        if(!x||!x.getClientRects().length)return false;
        for(let n=x;n;n=n.parentElement){const s=getComputedStyle(n);if(s.visibility==='hidden'||s.display==='none'||Number(s.opacity)<.05)return false;}
        const r=x.getBoundingClientRect();
        return r.width>0&&r.height>0&&r.right>0&&r.left<innerWidth&&r.bottom>0&&r.top<innerHeight;
      };
      const links=['home','about','services','contacts'].map(id=>({id,visible:[...(header?.querySelectorAll('nav a[href="#'+id+'"]')||[])].some(a=>visible(a)&&a.innerText.trim()&&document.getElementById(id))}));
      const toggle=header?.querySelector('button[data-tn-menu-toggle]');
      const nav=header?.querySelector('nav');
      return {header:visible(header),links,allLinks:links.every(x=>x.visible),toggleVisible:visible(toggle),
        expanded:toggle?.getAttribute('aria-expanded'),navCount:header?.querySelectorAll('nav').length||0,
        toggleCount:header?.querySelectorAll('button[data-tn-menu-toggle]').length||0,navDisplay:nav?getComputedStyle(nav).display:null,navId:nav?.id||null};
    });
    let navigation=await navState();
    let menuOperable=true;
    const menuInteraction={tested:false,initialExpanded:navigation.expanded,toggleCount:navigation.toggleCount||0,opened:null,closed:null,error:null};
    if(name==='mobile'){
      const toggle=page.locator('header[data-tn-header] button[data-tn-menu-toggle]');
      const toggleCount=await toggle.count();menuInteraction.toggleCount=toggleCount;
      if(toggleCount===1&&navigation.toggleVisible){
        menuInteraction.tested=true;
        try{
          const {opened,closed}=await probeMenu(toggle,navState,navigation.expanded);
          menuInteraction.opened={allLinks:opened.allLinks,expanded:opened.expanded,toggleVisible:opened.toggleVisible};
          menuInteraction.closed={allLinks:closed.allLinks,expanded:closed.expanded,toggleVisible:closed.toggleVisible};
          menuOperable=opened.allLinks&&opened.expanded==='true'&&closed.expanded==='false';navigation=opened;
        }catch(error){menuOperable=false;menuInteraction.error=String(error).slice(0,240);navigation=await navState();}
      }else{menuOperable=false;}
    }
    const responsiveNavigation=navigationContract?.controller==='trusted-mobile-navigation-v2'?
      (name==='mobile'?[await probeResponsiveMenu(page)]:await probeResponsiveMenuSizes(page,[
        {width:320,height:568},{width:390,height:844},{width:844,height:390},
        {width:768,height:1024},{width:834,height:1112},{width:1024,height:768},
        {width:1180,height:820},{width:1366,height:1024}
      ])):null;
    navigation={...navigation,menuOperable,menuInteraction,responsiveNavigation};
    const heroFraming=await page.locator('#home [data-tn-model]').evaluateAll(inspectHeroFraming);
    // Target the hero's own scroll track rather than relying only on whole-page quartiles.
    const targeted=[];
    if(name==='desktop'&&heroFraming.length){
      for(const f of [.18,.45]){
        await page.evaluate(f=>{
          const host=document.querySelector('#home [data-tn-model]');
          const track=host?.closest('[data-tn-camera-track]')||host;
          if(track){const r=track.getBoundingClientRect();window.scrollTo({top:scrollY+r.top+Math.max(innerHeight*.4,r.height-innerHeight*.35)*f,behavior:'instant'});}
        },f);
        await page.waitForTimeout(900);
        targeted.push(...await page.locator('[data-tn-model]').evaluateAll(nodes=>nodes.map((n,index)=>({index,path:n.dataset.tnModel,state:n.dataset.tnModelState,frames:Number(n.dataset.tnFrames||0),pose:n.dataset.tnCameraPose||'',motionPose:n.dataset.tnModelMotionPose||n.dataset.tnCameraPose||'',nativeMotion:!!n.dataset.tnModelMotionPose,preset:n.dataset.tnMotionPreset||'custom',canvas:!!n.querySelector('canvas')}))));
      }
    }
    const filmSamples=[];
    const isFilm=await page.locator('#home[data-tn-hero-film]').count()===1;
    const directedFilm=isFilm&&await page.locator('#home[data-tn-film-direction]').count()===1;
    const editorialFilm=isFilm&&await page.locator('#home[data-tn-film-editorial="1"]').count()===1;
    const directorContract=isFilm&&await page.locator('#home[data-tn-film-director="3"]').count()===1;
    const premiumContract=isFilm&&await page.locator('#home[data-tn-film-premium="1"]').count()===1;
    const productFilm=isFilm&&await page.locator('#home[data-tn-film-composition="product"]').count()===1;
    const pinnedFilm=await page.locator('#home[data-tn-film-version="2"]').count()===1;
    const backgroundFilm=await page.locator('#home[data-tn-film-background]').count()===1;
    const compactFilm=await page.locator('#home[data-tn-film-pace="compact"]').count()===1;
    const smoothFilm=await page.locator('#home[data-tn-film-engine="smooth"]').count()===1;
    const stableCamera=await page.locator('#home[data-tn-film-camera="stable"]').count()===1;
    if(isFilm){
      // Isolate deterministic scroll samples from mouse interaction.
      await page.mouse.move(-5,-5);
      await page.evaluate(()=>window.dispatchEvent(new Event('blur')));
      if(name==='mobile'){await page.emulateMedia({reducedMotion:'no-preference'});await page.waitForTimeout(500);}
      for(const fraction of (pinnedFilm?[0,.125,.25,.375,.5,.625,.75,.875,1,.25]:[0,.25,.5,.75,1,.25])){
        stage=name+' hero film '+fraction;
        await page.evaluate(f=>{
          const root=document.querySelector('#home[data-tn-hero-film]'),r=root.getBoundingClientRect();
          window.scrollTo({top:scrollY+r.top+Math.max(0,r.height-innerHeight)*f,behavior:'instant'});
        },fraction);
        await page.waitForTimeout(1000);
        if(smoothFilm&&pinnedFilm){
          // Slow software WebGL may need extra frames to reach the scroll target.
          await page.waitForFunction(f=>{
            const host=document.querySelector('#home [data-tn-model][data-tn-model-role="primary"]');
            return host?.dataset.tnModelState==='ready'&&Math.abs(Number(host.dataset.tnCameraProgress)-f)<=.0025;
          },fraction,{timeout:3500}).catch(()=>{});
        }
        const sample=await page.evaluate(()=>{
          const root=document.querySelector('#home[data-tn-hero-film]'),host=root.querySelector('[data-tn-model][data-tn-model-role="primary"]');
          const h=root.querySelector('h1'),copy=root.querySelector('.hero-content');
          if(!host||!h||!copy)return {ok:false};
          const r=host.getBoundingClientRect(),hr=h.getBoundingClientRect();
          const bounds=(host.dataset.tnModelScreenBounds||'').split(',').map(Number);
          const range=document.createRange();range.selectNodeContents(h);
          const rects=[...range.getClientRects()];
          const framed=bounds.length===4&&bounds.every(Number.isFinite)&&r.left+bounds[0]*r.width>=-2&&r.left+bounds[2]*r.width<=innerWidth+2&&r.top+bounds[1]*r.height>=-2&&r.top+bounds[3]*r.height<=innerHeight+2;
          const textVisible=Number(getComputedStyle(copy).opacity)>=.95&&rects.length>0&&rects.every(x=>x.left>=-2&&x.right<=innerWidth+2&&x.top>=0&&x.bottom<=innerHeight);
          const screen=root.querySelector('.tn-film-screen')?.getBoundingClientRect()
          const opacity=el=>{if(!el)return null;let alpha=1;for(let n=el;n&&n!==root.parentElement;n=n.parentElement){const s=getComputedStyle(n);if(s.visibility==='hidden'||s.display==='none')return 0;alpha*=Number(s.opacity)}return alpha}
          const descriptionEl=root.querySelector('.hero-sub'),actionsEl=root.querySelector('.hero-actions')
          const canvas=host.querySelector('canvas')?.getBoundingClientRect()
          const layer=root.querySelector('[data-tn-film-background-layer]')
          const lr=layer?.getBoundingClientRect()
          const contentWidth=document.documentElement.clientWidth;
          const centerX=bounds.length===4?(r.left+(bounds[0]+bounds[2])*r.width/2)/contentWidth:null
          const centerY=bounds.length===4?(r.top+(bounds[1]+bounds[3])*r.height/2)/innerHeight:null
          const overlayAbove=Boolean(layer&&copy.parentElement===layer.parentElement&&Number(getComputedStyle(copy).zIndex)>Number(getComputedStyle(layer).zIndex))
          const backgroundLayer=Boolean(layer&&host.parentElement===layer&&layer.parentElement===screenElement()&&getComputedStyle(layer).position==='absolute'&&getComputedStyle(host).visibility==='visible'&&Number(getComputedStyle(host).opacity)>.95)
          function screenElement(){return root.querySelector('.tn-film-screen')}
          const captions=[...root.querySelectorAll('[data-tn-film-caption]')].map(el=>{
            const {left,right,top,bottom}=el.getBoundingClientRect();
            return {text:el.textContent.trim(),opacity:opacity(el),left,right,top,bottom,
              fontSize:parseFloat(getComputedStyle(el).fontSize),start:Number(el.dataset.tnFilmStart),end:Number(el.dataset.tnFilmEnd)};
          });
          const motion=host.dataset.tnModelMotionPose?.split(',').map(Number);
          const tilt=host.dataset.tnModelTilt?.split(',').map(Number)||null;
          const editorialScale=Number(host.dataset.tnEditorialScale||1);
          const zone=(host.dataset.tnEditorialZone||'').split(',').map(Number);
          const modelBox={left:r.left+bounds[0]*r.width,top:r.top+bounds[1]*r.height,right:r.left+bounds[2]*r.width,bottom:r.top+bounds[3]*r.height};
          const overlap=(a,b)=>a.left<b.right-3&&a.right>b.left+3&&a.top<b.bottom-3&&a.bottom>b.top+3;
          const copyBox=copy.getBoundingClientRect();
          const rectRecord=({left,top,right,bottom})=>({left,top,right,bottom});
          const liveCopyElements=[h,descriptionEl,actionsEl,copy.querySelector('.hero-eyebrow')].filter(el=>el&&opacity(el)>.05);
          const liveCopy=liveCopyElements.map(el=>({...rectRecord(el.getBoundingClientRect()),element:el.className||el.tagName}));
          const liveCaptions=captions.filter(c=>c.opacity>.05);
          const premium=host.dataset.tnPremiumProduct==='1'&&root.dataset.tnPremiumLayout==='1'&&root.dataset.tnFilmPremium==='1'&&root.dataset.tnFilmComposition==='product'&&host.dataset.tnFilmDirection==='compact-product'&&innerWidth>=1200&&innerHeight>=700&&innerWidth/innerHeight>=1.5;
          const premiumCrop=premium&&host.dataset.tnPremiumCrop==='true'&&Number(host.dataset.tnCameraProgress)>.001&&Number(host.dataset.tnCameraProgress)<.999;
          const depthClipped=host.dataset.tnModelDepthClipped!=='false';
          const insideZone=zone.length===4&&zone.every(Number.isFinite)&&bounds.length===4&&bounds.every(Number.isFinite)&&bounds[0]>=zone[0]-.005&&bounds[2]<=zone[2]+.005&&(premiumCrop?bounds[1]>=-.31&&bounds[3]<=1.31&&bounds[3]-bounds[1]<=1.56:bounds[1]>=zone[1]-.005&&bounds[3]<=zone[3]+.005);
          const macroValid=premiumCrop&&insideZone&&!depthClipped;
          const editorialIssues=[];
          if(!insideZone)editorialIssues.push('model-outside-zone');
          if(!(editorialScale>0&&editorialScale<=(premium?2.5:1)))editorialIssues.push('invalid-scale');
          if(!liveCopy.every(b=>!overlap(b,modelBox)))editorialIssues.push('copy-model-overlap');
          if(!liveCaptions.every(c=>!overlap(c,modelBox)))editorialIssues.push('caption-model-overlap');
          if(liveCaptions.some(c=>liveCopy.some(b=>overlap(c,b))))editorialIssues.push('caption-copy-overlap');
          const editorialOk=editorialIssues.length===0;
          const directorScreen=(host.dataset.tnDirectorScreen||'').split(',').map(Number);
          const directorApplied=host.dataset.tnDirectorApplied==='true';
          const directorPointOk=directorScreen.length===3&&directorScreen.every(Number.isFinite)&&Math.abs(directorScreen[2])<=1&&(!directorApplied||(premium&&directorScreen[0]>=zone[0]-.005&&directorScreen[0]<=zone[2]+.005&&directorScreen[1]>=zone[1]-.005&&directorScreen[1]<=zone[3]+.005));
          return {directorVersion:host.dataset.tnDirectorVersion,directorMode:host.dataset.tnDirectorMode,directorFamily:host.dataset.tnDirectorFamily,directorPrimary:host.dataset.tnDirectorPrimary,directorSecondary:host.dataset.tnDirectorSecondary,directorParts:Number(host.dataset.tnDirectorParts),directorFocus:host.dataset.tnDirectorFocus,directorWeight:Number(host.dataset.tnDirectorWeight),directorScreen,directorApplied,directorPointOk,premium,premiumCrop,macroValid,depthClipped,premiumMaxHeight:Number(host.dataset.tnPremiumMaxHeight||0),editorialScale,editorialOk,editorialIssues,editorialModelBox:modelBox,editorialLiveCopy:liveCopy,editorialZone:zone,copyBox:{left:copyBox.left,top:copyBox.top,right:copyBox.right,bottom:copyBox.bottom},captions,motion,tilt,shotCoverage:host.dataset.tnModelShotCoverage==='1',experiencePhase:root.dataset.tnExperiencePhase??null,yaw:Number(host.dataset.tnRelativeYaw),objectYaw:Number(host.dataset.tnObjectYaw)*180/Math.PI,reveal:Number(root.dataset.tnFilmReveal),progress:Number(host.dataset.tnCameraProgress),framed,coverage:Number(host.dataset.tnModelCoverage),clipped:host.dataset.tnModelClipped==='true',compositionShift:host.dataset.tnModelCompositionShift||'',width:r.width,height:r.height,textVisible,textBottom:hr.bottom,modelTop:r.top,viewportWidth:innerWidth,viewportHeight:innerHeight,
            cameraMode:host.dataset.tnModelCameraMode,cameraDistance:Number(host.dataset.tnModelCameraDistance||0),scrollBehavior:getComputedStyle(document.documentElement).scrollBehavior,targetProgress:Number(host.dataset.tnModelTargetProgress??host.dataset.tnCameraProgress),frameElapsed:Number(host.dataset.tnModelFrameElapsed||0),pinMode:root.dataset.tnFilmPin,screenPosition:getComputedStyle(root.querySelector('.tn-film-screen')||root).position,bufferResizes:Number(host.dataset.tnModelBufferResizes||0),bufferWidth:host.querySelector('canvas')?.width,bufferHeight:host.querySelector('canvas')?.height,frames:Number(host.dataset.tnFrames||0),trackHeight:root.getBoundingClientRect().height,screenTop:screen?.top,screenHeight:screen?.height,screenWidth:screen?.width,direction:host.dataset.tnFilmDirection,speed:root.dataset.tnFilmSpeed,turn:Number(host.dataset.tnFilmEffectiveTurn??root.dataset.tnFilmTurn??180),title:Number(root.dataset.tnFilmTitle),description:Number(root.dataset.tnFilmDescription),actions:Number(root.dataset.tnFilmActions),actualTitle:opacity(h),actualDescription:opacity(descriptionEl),actualActions:opacity(actionsEl),canvasHeight:canvas?.height,canvasWidth:canvas?.width,canvasLeft:canvas?.left,canvasTop:canvas?.top,contentWidth,centerX,centerY,overlayAbove,backgroundLayer,layerLeft:lr?.left,layerTop:lr?.top,layerWidth:lr?.width,layerHeight:lr?.height};
        });
        filmSamples.push({...sample,fraction});
        if(((productFilm||directedFilm)?[0,.25,.5,.75,1]:[0,.5,1]).includes(fraction)&&filmSamples.length<=9)await capture(page,name+'-hero-film-'+Math.round(fraction*100)+'.png');
      }
    }
    let filmIdle=null;
    if(smoothFilm&&pinnedFilm){
      const model=page.locator('#home [data-tn-model][data-tn-model-role="primary"]');
      await page.waitForTimeout(700);
      const before=Number(await model.getAttribute('data-tn-frames')||0);
      await page.waitForTimeout(500);
      const after=Number(await model.getAttribute('data-tn-frames')||0);
      filmIdle={before,after,extraFrames:after-before};
    }
    let filmRelease=null;
    if(pinnedFilm){
      await page.evaluate(()=>{const root=document.querySelector('#home[data-tn-film-version="2"]'),r=root.getBoundingClientRect();window.scrollTo({top:scrollY+r.top+r.height-innerHeight+innerHeight*.35,behavior:'instant'});});
      await page.waitForTimeout(700);
      filmRelease=await page.evaluate(()=>{const screen=document.querySelector('#home .tn-film-screen').getBoundingClientRect();return {top:screen.top,bottom:screen.bottom,viewport:innerHeight}});
    }
    let shortFilm=null;
    let tabletFilm=null;
    if(pinnedFilm&&name==='desktop'){
      await page.setViewportSize({width:1100,height:540});
      await page.waitForTimeout(500);
      await page.evaluate(()=>{const root=document.querySelector('#home[data-tn-film-version="2"]'),r=root.getBoundingClientRect();window.scrollTo({top:scrollY+r.top+(r.height-innerHeight)*.5,behavior:'instant'});});
      await page.waitForTimeout(1000);
      shortFilm=await page.evaluate(()=>{const root=document.querySelector('#home[data-tn-film-version="2"]'),screen=root.querySelector('.tn-film-screen').getBoundingClientRect(),host=root.querySelector('[data-tn-model][data-tn-model-role="primary"]'),r=host.getBoundingClientRect();return {top:screen.top,height:screen.height,hostTop:r.top,hostHeight:r.height,viewport:innerHeight,progress:Number(host.dataset.tnCameraProgress),clipped:host.dataset.tnModelClipped==='true'}});
      await capture(page,'desktop-hero-film-short.png');
      if(directedFilm){
        const tabletSamples=[];
        for(const viewport of [{width:768,height:1024},{width:834,height:1112},{width:1024,height:768}]){
        await page.setViewportSize(viewport);
        await page.evaluate(()=>{const root=document.querySelector('#home[data-tn-film-direction]'),r=root.getBoundingClientRect();window.scrollTo({top:scrollY+r.top+(r.height-innerHeight)*.5,behavior:'instant'});});
        await page.waitForFunction(()=>Math.abs(Number(document.querySelector('#home [data-tn-model-role="primary"]')?.dataset.tnCameraProgress)-.5)<.003,{},{timeout:8000});
        const tabletSample=await page.evaluate(()=>{
          const host=document.querySelector('#home [data-tn-model-role="primary"]'),r=host.getBoundingClientRect();
          const root=document.documentElement;
          const overflow=Math.max(0,root.scrollWidth-root.clientWidth);
          const candidates=overflow>2?[...document.querySelectorAll('body *')].filter(e=>{
            const b=e.getBoundingClientRect();
            if(!b.width||!b.height||e.closest('[data-tn-carousel-track]')||!(b.right>root.clientWidth+2||b.left<-2))return false;
            for(let p=e.parentElement;p&&p!==document.body;p=p.parentElement){
              if(getComputedStyle(p).overflowX!=='visible')return false;
            }
            return true;
          }).map(e=>{const b=e.getBoundingClientRect(),s=getComputedStyle(e);return {
            tag:e.tagName.toLowerCase(),id:e.id||'',className:typeof e.className==='string'?e.className.slice(0,100):'',
            section:e.closest('[data-tn-section]')?.getAttribute('data-tn-section')||(e.closest('header')?'header':e.closest('footer')?'footer':''),
            left:Math.round(b.left),right:Math.round(b.right),width:Math.round(b.width),minWidth:s.minWidth,whiteSpace:s.whiteSpace,
            excess:Math.round(Math.max(b.right-root.clientWidth,-b.left,0))
          }}).sort((a,b)=>b.excess-a.excess).slice(0,12):[];
          return {overflow,overflowCandidates:candidates,
            clipped:host.dataset.tnModelClipped==='true',top:r.top,width:r.width,height:r.height,
            viewportWidth:innerWidth,viewportHeight:innerHeight};
        });
        tabletSamples.push(tabletSample);
        }
        const invalid=tabletSamples.find(t=>t.overflow>2||t.clipped||Math.abs(t.top)>3||t.width<t.viewportWidth*.97||t.height<t.viewportHeight*.97);
        tabletFilm={...(invalid||tabletSamples[1]),samples:tabletSamples};
      }
      await page.setViewportSize({width,height});
      await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));await page.waitForTimeout(500);
    }
    if(isFilm&&name==='mobile'){await page.emulateMedia({reducedMotion:'reduce'});await page.waitForTimeout(500);}
    const sceneDiagnostics={carousels:[],stories:[]};
    // Wait for actual state rather than a fixed sleep; keep a bounded deadline.
    const sceneWait={timeout:12000,polling:100};
    const carousels=page.locator('[data-tn-carousel]');
    const stories=page.locator('[data-tn-story]');
    // Test the actual trusted controls, independently of sampled whole-page screenshots.
    for(let i=0;i<Math.min(await carousels.count(),12);i++){
      const c=carousels.nth(i);
      const track=c.locator('[data-tn-carousel-track]');
      let ok=false;
      const details={index:i,ok:false,stage:'initial',reason:null};
      const snapshot=()=>c.evaluate(node=>{
        const track=node.querySelector('[data-tn-carousel-track]'),r=track?.getBoundingClientRect();
        const slides=[...node.querySelectorAll('[data-tn-slide]')];
        return {active:Number(node.dataset.tnActive),scrollLeft:track?.scrollLeft,maxScroll:track?track.scrollWidth-track.clientWidth:null,
          slideCenters:r?slides.map(el=>{const b=el.getBoundingClientRect();return Math.round(b.left+b.width/2-r.left-track.clientLeft-track.clientWidth/2)}):[],
          section:node.closest('[data-tn-section]')?.getAttribute('data-tn-section')||null};
      });
      const waitSlide=(index)=>page.waitForFunction(({i,index})=>{
        const node=document.querySelectorAll('[data-tn-carousel]')[i],track=node?.querySelector('[data-tn-carousel-track]');
        if(!track||Number(node.dataset.tnActive)!==index)return false;
        if(index===0)return track.scrollLeft<=3;
        const slide=node.querySelectorAll('[data-tn-slide]')[index];if(!slide)return false;
        const b=slide.getBoundingClientRect(),r=track.getBoundingClientRect();
        const centerError=Math.abs(b.left+b.width/2-r.left-track.clientLeft-track.clientWidth/2);
        return track.scrollLeft>5&&(centerError<=5||(index===node.querySelectorAll('[data-tn-slide]').length-1&&track.scrollWidth-track.clientWidth-track.scrollLeft<=3));
      },{i,index},sceneWait);
      try {
        if(!await c.isVisible())throw Error('Carousel not visible');
        await c.evaluate(el=>el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'}));
        await page.waitForTimeout(120);
        const count=await c.locator('[data-tn-slide]').count();
        await track.evaluate(el=>el.scrollTo({left:0,behavior:'instant'}));
        const modern=carouselContract?.version===2||await c.getAttribute('data-tn-carousel-runtime')==='2';
        details.stage='reset';
        if(modern&&count>1)await waitSlide(0);
        else await page.waitForTimeout(150);
        details.before=await snapshot();
        const before=await track.evaluate(el=>el.scrollLeft);
        details.runtime=modern?2:1;
        if(modern){
          details.stage='scrollbar';
          details.layout=await track.evaluate(el=>({width:el.clientWidth,scrollWidth:el.scrollWidth,scrollbar:getComputedStyle(el).scrollbarWidth,webkitDisplay:getComputedStyle(el,'::-webkit-scrollbar').display}));
          if(details.layout.scrollbar!=='none'&&details.layout.webkitDisplay!=='none')throw Error('Visible horizontal carousel scrollbar');
          if(await c.getAttribute('data-tn-carousel-runtime')!=='2')throw Error('Trusted carousel runtime missing');
        }
        details.stage='buttons';
        const button=c.locator('[data-tn-carousel-next]');
        if(count>=(sceneContract?.version===1?3:2)&&await button.isEnabled()){
          await button.evaluate(el=>el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'}));
          const buttonState=async()=>button.evaluate(el=>{
            const r=el.getBoundingClientRect(),s=getComputedStyle(el),cx=Math.max(0,Math.min(innerWidth-1,r.left+r.width/2)),cy=Math.max(0,Math.min(innerHeight-1,r.top+r.height/2)),top=document.elementFromPoint(cx,cy);
            const chain=[];for(let n=el;n&&chain.length<6;n=n.parentElement){const cs=getComputedStyle(n);chain.push({tag:n.tagName.toLowerCase(),className:n.className?.toString?.().slice(0,120)||'',opacity:cs.opacity,visibility:cs.visibility,pointerEvents:cs.pointerEvents,transform:cs.transform,zIndex:cs.zIndex});}
            return {rect:{left:r.left,top:r.top,right:r.right,bottom:r.bottom,width:r.width,height:r.height},visible:r.width>0&&r.height>0&&r.bottom>0&&r.right>0&&r.left<innerWidth&&r.top<innerHeight,opacity:s.opacity,visibility:s.visibility,pointerEvents:s.pointerEvents,zIndex:s.zIndex,disabled:el.disabled,topElement:top?.tagName?.toLowerCase()||null,topContains:!!(top&&(top===el||el.contains(top))),chain};
          });
          const waitButtonReady=async()=>{
            await button.waitFor({state:'visible',timeout:3000});
            await page.waitForFunction(({i})=>{const el=document.querySelectorAll('[data-tn-carousel]')[i]?.querySelector('[data-tn-carousel-next]');if(!el||el.disabled)return false;const r=el.getBoundingClientRect(),s=getComputedStyle(el),top=document.elementFromPoint(Math.max(0,Math.min(innerWidth-1,r.left+r.width/2)),Math.max(0,Math.min(innerHeight-1,r.top+r.height/2)));return r.width>0&&r.height>0&&r.bottom>0&&r.right>0&&r.left<innerWidth&&r.top<innerHeight&&s.visibility!=='hidden'&&s.display!=='none'&&Number(s.opacity)>0&&s.pointerEvents!=='none'&&(top===el||el.contains(top));},{i},{timeout:3000});
          };
          try{await waitButtonReady();details.buttonState=await buttonState();await button.click({timeout:3000});}
          catch(firstError){
            details.buttonState=await buttonState().catch(()=>({error:'state unavailable'}));
            details.retry='targeted-readiness-retry';
            await page.waitForTimeout(350);
            await button.evaluate(el=>el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'}));
            await waitButtonReady();
            details.buttonState=await buttonState();
            await button.click({timeout:3000});
          }
          details.stage='button-result';
          if(modern)await waitSlide(1);
          else await page.waitForFunction(({i,before})=>{
            const node=document.querySelectorAll('[data-tn-carousel]')[i];
            return Number(node?.dataset.tnActive)>0&&(node?.querySelector('[data-tn-carousel-track]')?.scrollLeft||0)>before+5;
          },{i,before},sceneWait);
          details.afterButton=await snapshot();
          ok=true;
        }
        if(modern){
          if(!ok&&count>1)throw Error('Next button did not advance');
          if(count>1){
            details.stage='wheel';
            await track.evaluate(el=>el.scrollTo({left:0,behavior:'instant'}));
            await waitSlide(0);
            await track.hover({timeout:3000});
            await page.mouse.wheel(0,180);
            await waitSlide(1);
            details.wheel=true;
            details.stage='keyboard';
            await track.focus();
            await track.press('Home');
            await waitSlide(0);
            details.keyboard=true;
          }
          if(count===1&&!sceneContract?.carousel)ok=true;
        }
        await track.evaluate(el=>el.scrollTo({left:0,behavior:'instant'}));
        details.stage='complete';
      }catch(error){ok=false;details.reason=String(error).slice(0,400);details.after=await snapshot().catch(()=>null);}
      sceneDiagnostics.carousels.push({...details,ok});
    }
    // New exports must not introduce custom visible horizontal scrollers.
    // Report the precise element, not merely the document's overflow status.
    if(carouselContract?.version===2){
      sceneDiagnostics.visibleHorizontalScrollbars=await page.evaluate(()=>[...document.querySelectorAll('body *')].filter(el=>{
        if(!el.getClientRects().length||el.clientWidth===0||el.scrollWidth-el.clientWidth<=2)return false;
        const s=getComputedStyle(el);
        return ['auto','scroll'].includes(s.overflowX)&&s.scrollbarWidth!=='none'&&getComputedStyle(el,'::-webkit-scrollbar').display!=='none';
      }).slice(0,20).map(el=>({tag:el.tagName.toLowerCase(),id:el.id||'',className:typeof el.className==='string'?el.className.slice(0,120):'',width:el.clientWidth,scrollWidth:el.scrollWidth})));
    }
    for(let i=0;i<Math.min(await stories.count(),6);i++){
      const story=stories.nth(i),chapters=story.locator('[data-tn-story-chapter]');
      let ok=false;
      const details={index:i,stage:'initial',reason:null};
      const snapshot=()=>story.evaluate(node=>({active:Number(node.dataset.tnActive),scrollY:window.scrollY,section:node.closest('[data-tn-section]')?.getAttribute('data-tn-section')||null,centers:[...node.querySelectorAll('[data-tn-story-chapter]')].map(el=>{const r=el.getBoundingClientRect();return Math.round(r.top+r.height/2-innerHeight/2)})}));
      const waitChapter=index=>page.waitForFunction(({i,index})=>{
        const node=document.querySelectorAll('[data-tn-story]')[i];
        if(!node||Number(node.dataset.tnActive)!==index)return false;
        const centers=[...node.querySelectorAll('[data-tn-story-chapter]')].map(el=>{const r=el.getBoundingClientRect();return Math.abs(r.top+r.height/2-innerHeight/2)});
        return Number.isFinite(centers[index])&&centers[index]<=Math.min(...centers)+2;
      },{i,index},sceneWait);
      try{
        if(!await story.isVisible())throw Error('Story not visible');
        const count=await chapters.count();details.count=count;
        if(count<2)throw Error('Story has fewer than two chapters');
        details.stage='first';
        await chapters.first().evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
        await waitChapter(0);details.first=await snapshot();
        details.stage='last';
        await chapters.last().evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
        await waitChapter(count-1);details.last=await snapshot();
        ok=true;details.stage='complete';
      }catch(error){details.reason=String(error).slice(0,400);details.after=await snapshot().catch(()=>null);}
      sceneDiagnostics.stories.push({...details,ok});
    }
    const storyVisualLayouts=await page.locator('[data-tn-story]').evaluateAll(nodes=>nodes.map((story,index)=>{
      const chapters=[...story.querySelectorAll('[data-tn-story-chapter]')];
      const compact=matchMedia('(max-width:760px), (prefers-reduced-motion: reduce)').matches;
      const section=story.closest('section[data-tn-section]')?.dataset.tnSection||null;
      const measure=node=>{
        if(!node)return null;
        const r=node.getBoundingClientRect(),s=getComputedStyle(node);
        return {width:r.width,height:r.height,scrollHeight:node.scrollHeight,clientHeight:node.clientHeight,display:s.display,position:s.position,overflow:s.overflow};
      };
      if(compact){
        const visuals=chapters.map(chapter=>chapter.querySelector('.tn-story-mobile-visual'));
        const visualsOk=visuals.length===chapters.length&&visuals.length>0&&visuals.every(visual=>{
          if(!visual||getComputedStyle(visual).display==='none')return false;
          const child=visual.firstElementChild;
          if(!child)return false;
          const a=visual.getBoundingClientRect(),b=child.getBoundingClientRect();
          return a.width>0&&a.height>0&&b.width>0&&b.height>0&&child.scrollHeight<=child.clientHeight+4;
        });
        const captionsOk=chapters.length>0&&chapters.every(chapter=>{
          const caption=chapter.querySelector('.tn-story-caption');
          const heading=caption?.querySelector('h3');
          const paragraph=caption?.querySelector('p');
          return !!heading&&!!paragraph&&heading.getBoundingClientRect().height>0&&paragraph.getBoundingClientRect().height>0;
        });
        const chapterDetails=chapters.slice(0,5).map((chapter,i)=>{
          const visual=visuals[i],caption=chapter.querySelector('.tn-story-caption');
          return {chapter:i,visual:measure(visual),child:measure(visual?.firstElementChild),heading:measure(caption?.querySelector('h3')),paragraph:measure(caption?.querySelector('p'))};
        });
        return {index,section,mode:'mobile',chapters:chapters.length,visualsOk,captionsOk,chapterDetails,ok:visualsOk&&captionsOk};
      }
      const stage=story.querySelector('.tn-story-stage');
      const visual=story.querySelector('.tn-story-visual');
      const child=visual?.firstElementChild;
      const a=stage?.getBoundingClientRect(),b=visual?.getBoundingClientRect(),c=child?.getBoundingClientRect();
      const sticky=!!stage&&getComputedStyle(stage).position==='sticky';
      const visualOk=!!child&&!!b&&!!c&&b.width>0&&b.height>innerHeight*.35&&c.width>0&&c.height>0&&c.height<=b.height+4;
      return {index,section,mode:'desktop',chapters:chapters.length,sticky,visualOk,stage:measure(stage),visual:measure(visual),child:measure(child),viewportHeight:innerHeight,ok:chapters.length>=2&&sticky&&visualOk&&a.height>innerHeight*.4};
    }));
    let heroObject=null;
    if(sceneContract?.heroPreset){
      stage=name+' procedural hero checks';
      await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
      const object=page.locator('#home [data-tn-hero-object]');
      if(name==='desktop') await page.waitForFunction(()=>document.querySelector('#home [data-tn-hero-object]')?.dataset.tnObjectState==='ready',{},{timeout:12000}).catch(()=>{});
      if(await object.count()===1){
        const inspect=()=>object.evaluate(el=>{
          const r=el.getBoundingClientRect(),home=el.closest('#home'),h=home.getBoundingClientRect();
          const shown=node=>{if(!node)return false;const b=node.getBoundingClientRect();const s=getComputedStyle(node);return b.width>0&&b.height>0&&s.display!=='none'&&s.visibility!=='hidden'&&Number(s.opacity)>.05;};
          const primary=el.dataset.tnObjectState==='ready'?el.querySelector('canvas'):el.querySelector('.tn-product-fallback');
          const overlap=[...home.querySelectorAll('h1,a[href="#contacts"],a[href="#services"]')].some(n=>{
            const b=n.getBoundingClientRect(),area=Math.max(0,Math.min(r.right,b.right)-Math.max(r.left,b.left))*Math.max(0,Math.min(r.bottom,b.bottom)-Math.max(r.top,b.top));
            return b.width*b.height>0&&area/(b.width*b.height)>.05;
          });
          const desktop=innerWidth>760;
          return {preset:el.dataset.tnObjectPreset,state:el.dataset.tnObjectState,pose:el.dataset.tnObjectPose||null,width:r.width,height:r.height,viewportWidth:innerWidth,viewportHeight:innerHeight,overlap,layoutOk:shown(el)&&shown(primary)&&!overlap&&r.width>=Math.min(h.width,innerWidth)*(desktop?.28:.65)&&r.height>=innerHeight*(desktop?.38:.24)&&r.left>=-2&&r.right<=innerWidth+2};
        });
        await page.waitForTimeout(500);
        const first=await inspect();
        let second=null;
        if(name==='desktop'){
          await page.evaluate(()=>{const h=document.querySelector('#home').getBoundingClientRect();window.scrollTo({top:Math.min(h.height*.22,innerHeight*.25),behavior:'instant'});});
          await page.waitForTimeout(900);
          second=await inspect();
          await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
          await page.waitForTimeout(300);
        }
        heroObject={first,second,layoutOk:first.preset===sceneContract.heroPreset&&first.layoutOk,motionOk:name!=='desktop'||(first.state==='ready'&&second?.state==='ready'&&first.pose!==null&&second.pose!==null&&Math.abs(Number(first.pose)-Number(second.pose))>=.05)};
      }else heroObject={layoutOk:false,motionOk:false,count:await object.count()};
    }
    let heroActions=null;
    if(pinnedFilm){
      stage=name+' revealed hero actions';
      heroActions=await probeFilmActions(page,name);
    }
    const heroLayout=pinnedFilm?heroActions.layout:await page.locator('#home').evaluate(hero=>{
      const image=hero.querySelector('.hero-photo');
      const heading=hero.querySelector('h1');
      const cta=hero.querySelector('a[href="#contacts"],a[href="#services"]');
      const content=hero.querySelector('.hero-content')||hero;
      if(!heading||!cta)return false;
      const b=content.getBoundingClientRect(),h=heading.getBoundingClientRect(),c=cta.getBoundingClientRect();
      const within=(inner,outer)=>inner.left>=outer.left-2&&inner.right<=outer.right+2&&inner.top>=outer.top-2&&inner.bottom<=outer.bottom+2;
      let noOverlap=true;
      if(image){
        const a=image.getBoundingClientRect();
        const overlayBackground=hero.querySelector('.hero-media .hero-veil')!==null;
        noOverlap=overlayBackground||(a.right<=b.left+2||a.left>=b.right-2||a.bottom<=b.top+2||a.top>=b.bottom-2);
      }
      const mobile=innerWidth<=760;
      return noOverlap&&within(h,b)&&within(c,b)&&c.height>0&&(mobile?c.bottom<=hero.getBoundingClientRect().bottom+2:true);
    });
    const end=steps.at(-1);
    const brokenAfterScroll=await page.evaluate(()=>[...document.images].filter(i=>i.complete&&!i.naturalWidth).length);
    const motionChanged=steps.some((x,i)=>i>0&&JSON.stringify(x.layers)!==JSON.stringify(steps[i-1].layers))||filmSamples.some((x,i)=>i>0&&x.yaw!==filmSamples[i-1].yaw);
    const progressOk=steps.every(x=>x.scale!==null&&Math.abs(x.scale-x.actual)<.08&&Math.abs(x.top)<2&&x.width>=x.viewport-24)&&end.actual>.95;
    const checks={rendered:result.bodyText>80,noHorizontalOverflow:result.overflow<=2&&steps.every(s=>s.horizontalOverflow<=2),footer:result.footer&&result.footerLinks>0,progress:progressOk,noBrokenImages:Math.max(result.brokenImages,brokenAfterScroll)===0,noJsErrors:errors.length===0,noMissingAssets:missing.length===0,noExternalRequests:blocked.length===0};
    let sceneComponentDiagnostics=null;
    checks.completeSections=sections.every(x=>x.exists&&x.visible&&x.reachable&&x.heading&&x.textLength>=45);
    // A semantic section can still be technically present while its real
    // content is hidden, broken or replaced by an empty full-screen box. Keep
    // this as a separate production gate so repairs receive precise evidence.
    checks.visualQuality=sections.every(x=>x.visualQuality?.ok===true);
    if(commercialContract){
      const gallery=page.locator('main section#gallery[data-tn-section="gallery"] [data-tn-carousel-runtime="2"]');
      checks.completeSections=checks.completeSections&&await gallery.count()>0;
      if(await gallery.count()===0)sections.push({id:'gallery',exists:true,reason:'Missing trusted carousel',heading:false,textLength:0});
    }
    checks.navigationRuntime=navigationContract?.version===1;
    checks.headerNavigation=navigation.header&&navigation.allLinks&&menuOperable&&(name!=='desktop'||!navigation.toggleVisible);
    if(responsiveNavigation)checks.responsiveNavigation=responsiveNavigation.length>0&&responsiveNavigation.every(x=>x.ok);
    if(contactContract?.length) checks.publicContacts=await page.evaluate(entries=>['#contacts','footer[data-tn-footer]'].every(selector=>{
      const target=document.querySelector(selector);
      return entries.every(entry=>[...(target?.querySelectorAll('[data-tn-contact]')||[])].some(n=>{
        const r=n.getBoundingClientRect(),s=getComputedStyle(n);
        return n.dataset.tnContact===entry.key&&n.textContent.includes(entry.value)&&(!entry.href||n.getAttribute('href')===entry.href)&&r.width>0&&r.height>0&&s.display!=='none'&&s.visibility!=='hidden';
      }));
    }),contactContract);
    checks.heroCTA=pinnedFilm?heroActions.cta:sections.some(x=>x.id==='home'&&x.cta);
    checks.heroLayout=heroLayout;
    const heroFilmFailures=[];
    if(pinnedFilm){
      const first=filmSamples[0],last=filmSamples[8],reverse=filmSamples[9],quarter=filmSamples[2],middle=filmSamples[4],late=filmSamples[7];
      const forward=filmSamples.slice(0,9);
      const coverageOf=s=>s.coverage/(editorialFilm?s.editorialScale||1:1);
      const validFraming=s=>Number.isFinite(s.coverage)&&coverageOf(s)>=.55&&((s.framed&&!s.clipped&&s.coverage<=.98)||(s.macroValid&&s.editorialOk&&s.coverage<=1.56));
      const premiumFilm=premiumContract&&first.direction==='compact-product'&&width>=1200&&height>=700&&width/height>=1.5;
      if(directorContract){
        const signature=s=>[s.directorMode,s.directorFamily,s.directorPrimary,s.directorSecondary,s.directorParts].join('|');
        checks.heroDirectorPlan=filmSamples.length===10&&filmSamples.every(s=>s.directorVersion==='3'&&['metadata','geometry','center'].includes(s.directorMode)&&signature(s)===signature(first)&&Number.isInteger(s.directorParts)&&s.directorParts>=0&&s.directorParts<=256&&Number.isFinite(s.directorWeight)&&s.directorWeight>=0&&s.directorWeight<=1&&s.directorPointOk)&&first.directorWeight<=.001&&last.directorWeight<=.001&&middle.directorWeight>=.99&&Math.abs(reverse.directorWeight-quarter.directorWeight)<=.01&&reverse.directorFocus===quarter.directorFocus;
        if(!checks.heroDirectorPlan)console.log('DIRECTOR_DIAGNOSTICS: '+JSON.stringify(filmSamples.map(s=>({fraction:s.fraction,version:s.directorVersion,mode:s.directorMode,focus:s.directorFocus,weight:s.directorWeight,screen:s.directorScreen,applied:s.directorApplied,ok:s.directorPointOk}))));
      }
      if(editorialFilm){
        checks.heroEditorialLayout=filmSamples.length===10&&filmSamples.every(s=>s.editorialOk&&s.editorialScale>=.25);
        if(!checks.heroEditorialLayout)console.log('EDITORIAL_DIAGNOSTICS: '+JSON.stringify({device:name,samples:filmSamples.filter(s=>!s.editorialOk||s.editorialScale<.25).map(s=>({fraction:s.fraction,issues:s.editorialIssues,zone:s.editorialZone,scale:s.editorialScale,model:s.editorialModelBox,copy:s.editorialLiveCopy,captions:s.captions.filter(c=>c.opacity>.05)}))}));
      }
      const earlyDescription=filmSamples[3],earlyActions=filmSamples[5];
      const captionsReady=compactFilm
        ? earlyDescription.description>.5&&(earlyDescription.actualDescription===null||earlyDescription.actualDescription>.5)&&earlyDescription.actions<=.01&&earlyActions.actions>=.99&&(earlyActions.actualActions===null||earlyActions.actualActions>=.95)
        : middle.description>.5&&(middle.actualDescription===null||middle.actualDescription>.5)&&middle.actions<=.01&&late.actions>=.99&&(late.actualActions===null||late.actualActions>=.95);
      const trackSizes=({focused:[3.5,4.5],balanced:[3.8,4.8],calm:[4.5,5.5]})[first.speed];
      const compactTrackOk=!compactFilm||(backgroundFilm&&filmSamples.every(s=>Math.abs(s.trackHeight-s.viewportHeight*(directedFilm?trackSizes?.[s.viewportWidth<=760?0:1]:s.viewportWidth<=760?1.8:2.2))<=3));
      const smoothOk=!smoothFilm||(filmIdle&&filmIdle.before>0&&filmIdle.extraFrames>=0&&filmIdle.extraFrames<=1&&filmSamples.every(s=>((s.pinMode==='native'&&s.screenPosition==='sticky')||(s.pinMode==='transform'&&s.screenPosition==='absolute'))&&s.bufferResizes===first.bufferResizes&&s.bufferResizes>0&&s.bufferWidth===first.bufferWidth&&s.bufferHeight===first.bufferHeight));
      for(const sample of filmSamples){
        if(!validFraming(sample)){
          heroFilmFailures.push({fraction:sample.fraction,check:'framing',coverage:sample.coverage,framed:sample.framed,clipped:sample.clipped,expectedCoverage:[.55,.98]});
        }
      }
      checks.heroFilm=filmSamples.length===10&&filmSamples.every(s=>validFraming(s)&&Math.abs(s.screenTop)<=3&&Math.abs(s.screenHeight-s.viewportHeight)<=3&&s.screenWidth>=s.viewportWidth*.97&&Math.abs(s.modelTop)<=3&&s.height>=s.viewportHeight*.97&&s.width>=s.viewportWidth*.97&&s.canvasHeight>=s.viewportHeight*.97&&s.canvasWidth>=s.viewportWidth*.97&&Number.isFinite(s.objectYaw))&&
        (premiumFilm?first.title>=.99&&first.actualTitle>=.95&&first.description>=.99&&(first.actualDescription===null||first.actualDescription>=.95)&&quarter.title>=.99&&quarter.description>=.99&&earlyActions.actions>=.99: first.title<=.01&&first.description<=.01&&first.actions<=.01&&first.actualTitle<=.01&&first.actualDescription<=.01&&first.actualActions<=.01&&quarter.title>.5&&quarter.actualTitle>.5&&quarter.description<=.01&&captionsReady)&&compactTrackOk&&smoothOk&&(!stableCamera||filmSamples.every(s=>s.scrollBehavior==='auto'&&['fixed','track'].includes(s.cameraMode)&&s.cameraDistance>0))&&last.textVisible&&
        Math.abs(last.objectYaw-first.objectYaw-last.turn)<=1&&forward.every((s,i)=>i===0||Math.abs(s.objectYaw-forward[i-1].objectYaw-first.turn/8)<=1.5)&&Math.abs(reverse.objectYaw-quarter.objectYaw)<=1&&
        filmRelease?.top < -filmRelease?.viewport*.25&&(name!=='desktop'||(shortFilm&&Math.abs(shortFilm.top)<=3&&Math.abs(shortFilm.height-shortFilm.viewport)<=3&&Math.abs(shortFilm.hostTop)<=3&&shortFilm.hostHeight>=shortFilm.viewport*.97&&shortFilm.progress>.4&&shortFilm.progress<.7&&!shortFilm.clipped));
      if(backgroundFilm){
        const origin=first.objectYaw
        checks.heroBackgroundCenter=filmSamples.every(s=>s.backgroundLayer&&s.overlayAbove&&Math.abs(s.layerLeft)<=3&&Math.abs(s.layerTop)<=3&&Math.abs(s.layerWidth-s.contentWidth)<=3&&Math.abs(s.layerHeight-s.viewportHeight)<=3&&Math.abs(s.canvasLeft)<=3&&Math.abs(s.canvasTop)<=3&&Math.abs(s.canvasWidth-s.contentWidth)<=3&&Number.isFinite(s.centerX)&&Number.isFinite(s.centerY)&&(editorialFilm?s.editorialOk:Math.abs(s.centerX-.5)<=(productFilm?.08:.035)&&Math.abs(s.centerY-.5)<=(productFilm?.05:.035)))
        const expectedTurn=first.turn;
        checks.heroFullTurn=(directedFilm?[0,25,45,90,120,150]:[180,360]).includes(expectedTurn)&&filmSamples.every(s=>s.turn===expectedTurn)&&[0,2,4,6,8].every((index,i)=>Math.abs(filmSamples[index].objectYaw-origin-i*expectedTurn/4)<=1.5)
        if(directedFilm){
          if(name==='desktop')checks.tabletFilm=!!tabletFilm&&tabletFilm.overflow<=2&&!tabletFilm.clipped&&
            Math.abs(tabletFilm.top)<=3&&tabletFilm.width>=tabletFilm.viewportWidth*.97&&tabletFilm.height>=tabletFilm.viewportHeight*.97;
          const turns={'large-static':0,'large-dynamic':90,'compact-product':150,organic:25,abstract:150,'human-scale':45,universal:0};
          checks.heroDirection=Object.hasOwn(turns,first.direction)&&([0,turns[first.direction]].includes(expectedTurn)||(first.direction==='compact-product'&&expectedTurn===120))&&
            filmSamples.every(s=>s.direction===first.direction);
          const smooth=value=>{const x=Math.max(0,Math.min(1,value));return x*x*(3-2*x);};
          checks.heroCaptionTimeline=first.captions?.length>=1&&first.captions.length<=5&&
            first.captions.every(({start,end},i)=>0<=start&&start<end&&end<=1&&(!i||first.captions[i-1].end<=start))&&
            filmSamples.every(s=>s.captions?.length===first.captions.length&&s.captions.filter(c=>c.opacity>.05).length<=1&&
              s.captions.every(({start,end,opacity})=>{
                const fade=(end-start)*.2;
                const enter=start===0?1:smooth((s.progress-start)/fade);
                const leave=end===1?1:smooth((end-s.progress)/fade);
                return Math.abs(opacity-Math.min(enter,leave))<=.025;
              }));
        }
        if(productFilm||directedFilm){
          const beats=[first,quarter,middle,filmSamples[6],last];
          if(first.captions?.length===5||(!directedFilm&&productFilm))checks.heroCaptions=heroCaptionsValid(beats,reverse,quarter,editorialFilm);
          const changes=(start,end)=>new Set(beats.map(s=>s.motion?.slice(start,end).join(','))).size>=3;
          const shotContrast=!first.shotCoverage||(coverageOf(middle)-coverageOf(first)>=.17&&coverageOf(middle)-coverageOf(last)>=.17);
          if(premiumFilm){
            // Measure actual projection, not the normalized pre-zoom value.
            const capable=middle.premiumMaxHeight>=1.12;
            checks.heroPremiumShots=filmSamples.every(s=>s.premium&&validFraming(s)&&s.editorialOk)&&first.captions?.length>=1&&filmSamples.every(s=>s.captions.every(c=>c.fontSize>=28))&&(!capable||(middle.macroValid&&middle.coverage>=Math.min(1.45,middle.premiumMaxHeight*.98)&&middle.coverage>=Math.max(first.coverage,last.coverage)*1.30));
            if(!checks.heroPremiumShots)console.log('PREMIUM_SHOT_DIAGNOSTICS: '+JSON.stringify(beats.map(s=>({fraction:s.fraction,coverage:s.coverage,macroValid:s.macroValid,maxHeight:s.premiumMaxHeight,font:s.captions.map(c=>c.fontSize)}))));
          }
          checks.heroCameraAndLight=shotContrast&&beats.every(s=>s.motion?.length===11&&s.motion.every(Number.isFinite))&&
            changes(0,3)&&changes(8,11)&&(!productFilm||first.direction==='universal'||editorialFilm||quarter.centerX-filmSamples[6].centerX>.1);
        }
        if(!checks.heroFilm||!checks.heroFullTurn){
          console.log('FILM_DIAGNOSTICS: '+JSON.stringify({device:name,failures:heroFilmFailures,captionsReady,compactTrackOk,smoothOk,filmIdle,filmRelease,shortFilm,samples:filmSamples.map(s=>({fraction:s.fraction,progress:s.progress,targetProgress:s.targetProgress,angle:s.objectYaw,expectedAngle:origin+s.fraction*expectedTurn,frameElapsed:s.frameElapsed,cameraMode:s.cameraMode,cameraDistance:s.cameraDistance,screenTop:s.screenTop,pinMode:s.pinMode,bufferResizes:s.bufferResizes,coverage:s.coverage,clipped:s.clipped,compositionShift:s.compositionShift}))}))
        }
      }
    } else if(isFilm){
      const [start,q,mid,late,end,reverse]=filmSamples;
      checks.heroFilm=filmSamples.length===6&&filmSamples.every(s=>s.framed&&!s.clipped&&s.coverage>=.62&&s.coverage<=.98&&s.width>=s.viewportWidth*.7&&s.height>=s.viewportHeight*(name==='desktop'?.38:.25)&&Number.isFinite(s.yaw))&&
        start.reveal<=.05&&start.progress<=.05&&q.reveal<=.05&&mid.progress>q.progress+.1&&late.reveal>=.95&&late.textVisible&&end.textVisible&&
        Math.abs(end.yaw-start.yaw)>=60&&Math.abs(mid.yaw-start.yaw)>=20&&Math.abs(end.yaw-mid.yaw)>=15&&Math.abs(reverse.yaw-q.yaw)<=5;
    }
    if(sceneContract?.heroPreset){checks.heroObjectLayout=heroObject?.layoutOk===true;if(name==="desktop")checks.heroObjectMotion=heroObject?.motionOk===true;}
    const distinctServiceCards=distinctOfferingCount(offeringRows);
    const serviceCardSections=offeringRows.map(({id,distinctCards})=>({id,distinctCards}));
    checks.serviceCards=distinctServiceCards>=3;
    if(aboutMetrics.present) checks.aboutMetrics=aboutMetrics.count>0&&aboutMetrics.complete&&aboutMetrics.values.every(Boolean);
    if(report.profile==='cinema'||storyVisualLayouts.length) checks.storyVisuals=storyVisualLayouts.length>0&&storyVisualLayouts.every(x=>x.ok);
    if(modelPlacementContract?.version===1){
      // Check every scroll sample, not just visible canvases. Hidden duplicate
      // instances also consume WebGL resources and violate the new contract.
      const currentModels=await page.locator('[data-tn-model]').evaluateAll(nodes=>nodes.map(n=>({path:n.dataset.tnModel,section:n.closest('section[data-tn-section]')?.dataset.tnSection||null})));
      checks.heroModelPlacement=expectedModels.length===1&&[...steps.map(x=>x.models),currentModels].every(models=>models.length===1&&models[0].section==='home'&&models[0].path===expectedModels[0]);
    }
    if(expectedModels.length && report.profile==='cinema') checks.heroImportedModel=sections.some(x=>x.id==='home'&&x.heroModel);
    if(expectedModels.length){
      const observed=[...steps.flatMap(x=>x.models),...sectionModelSamples,...targeted];
      if(report.profile==='cinema') checks.heroFraming=heroFramingValid(heroFraming,name);
      checks.importedModelsReady=expectedModels.every(path=>observed.some(m=>m.path===path&&m.state==='ready'&&m.canvas&&m.frames>0));
      if(name==='desktop') {
        // Require a changed pose within the SAME DOM instance. Distinct static
        // models of the same path cannot masquerade as movement.
        const varied=(path,field)=>{
          const matching=observed.filter(m=>m.path===path&&m.state==='ready'&&m.frames>0&&m[field]);
          const instances=new Set(matching.map(m=>m.index));
          return [...instances].some(i=>new Set(matching.filter(m=>m.index===i).map(m=>m[field])).size>=2);
        };
        if(observed.some(m=>m.nativeMotion)) checks.modelMotionChanges=expectedModels.every(path=>varied(path,'motionPose'));
        else checks.cameraChanges=expectedModels.every(path=>varied(path,'pose'));
      }
    }
    if(report.profile==='cinema') {checks.scenes=result.scenes>=3;if(name==='desktop') checks.scrollMotion=motionChanged;}
    if(sceneContract?.version===1||sceneDiagnostics.carousels.length||sceneDiagnostics.stories.length){
      if(sceneContract?.version===1) {
        const allowedSections=Array.isArray(sceneContract.allowedSections)&&sceneContract.allowedSections.length
          ? sceneContract.allowedSections.filter(section=>/^[a-z][a-z0-9-]{0,31}$/.test(section))
          : ['about','services','benefits','portfolio'];
        const middle=allowedSections.map(section=>`[data-tn-section="${section}"]`).join(',');
        sceneComponentDiagnostics=await page.evaluate(selector=>{
          const sections=[...document.querySelectorAll(selector)];
          const rows=sections.map(section=>({
            section:section.getAttribute('data-tn-section'),
            scene:section.getAttribute('data-tn-scene'),
            carousel:!!section.querySelector('[data-tn-carousel]'),
            story:!!section.querySelector('[data-tn-story]')
          }));
          return {rows,carousel:rows.some(row=>row.carousel),story:rows.some(row=>row.story)};
        },middle);
        checks.sceneComponents=sceneComponentDiagnostics.carousel&&sceneComponentDiagnostics.story;
      }
      if(sceneContract?.version===1||sceneDiagnostics.carousels.length) checks.carouselControls=sceneDiagnostics.carousels.length>0&&sceneDiagnostics.carousels.every(x=>x.ok);
      if(sceneContract?.version===1||sceneDiagnostics.stories.length) checks.storyProgress=sceneDiagnostics.stories.length>0&&sceneDiagnostics.stories.every(x=>x.ok);
    }
    if(carouselContract?.version===2){
      checks.noVisibleHorizontalScrollbars=sceneDiagnostics.visibleHorizontalScrollbars.length===0;
      checks.carouselRuntime=await carousels.count()<=12&&sceneDiagnostics.carousels.every(x=>x.runtime===2&&x.ok);
    }
    let heroPointer=null;
    if(pinnedFilm&&(await page.locator('#home[data-tn-film-pointer="1"], #home [data-tn-pointer-runtime="1"]').count())>0){
      stage=name+' hero pointer interaction';
      heroPointer=await probeHeroPointer(page,name);
      checks.heroPointer=heroPointer.ok;
      checks.noJsErrors=checks.noJsErrors&&errors.length===0;
      checks.noMissingAssets=checks.noMissingAssets&&missing.length===0;
      checks.noExternalRequests=checks.noExternalRequests&&blocked.length===0;
    }
    let photoCoverage=null;
    if(photoContract){
      photoCoverage=await page.evaluate(inspectPhotoCoverage,{...photoContract,device:name});
      checks.photographicCoverage=photoCoverage.ok;
      if(!photoCoverage.ok)console.log('PHOTO_COVERAGE_DIAGNOSTICS: '+JSON.stringify(photoCoverage));
    }
    let pages=[];
    if(report.pagePlan){
      stage=name+' multipage audit';
      nestedPreview=true;
      pages=await auditPages({page,root:origin+previewPrefix,pages:report.pagePlan,device:name,capture,errors,missing,blocked,contactContract,animatedNavigation:navigationContract?.controller==='trusted-mobile-navigation-v2'});
      checks.multipage=pages.length===report.pagePlan.length&&pages.every(p=>p.passed);
    }
    const diagnostics=Object.entries(checks).filter(([,passed])=>passed!==true).map(([check])=>({
      code:'BROWSER_'+check.replace(/[^A-Za-z0-9]+/g,'_').toUpperCase(),
      device:name,page:'index.html',selector:check==='sceneComponents'?'[data-tn-section]':null,
      component:check==='sceneComponents'?'SceneCarousel/SceneStory':null,
      expected:true,actual:checks[check],viewport:{width,height},
      reason:['carouselControls','carouselRuntime'].includes(check)?sceneDiagnostics.carousels.filter(x=>!x.ok):check==='storyProgress'?sceneDiagnostics.stories.filter(x=>!x.ok):check==='tabletFilm'?tabletFilm:check==='heroDirectorPlan'?filmSamples.map(s=>({fraction:s.fraction,mode:s.directorMode,focus:s.directorFocus,weight:s.directorWeight,screen:s.directorScreen,applied:s.directorApplied,ok:s.directorPointOk})):check==='heroPremiumShots'?filmSamples.map(s=>({fraction:s.fraction,coverage:s.coverage,macroValid:s.macroValid,maxHeight:s.premiumMaxHeight,issues:s.editorialIssues})):check==='heroEditorialLayout'?filmSamples.filter(s=>!s.editorialOk||s.editorialScale<.25).map(s=>({fraction:s.fraction,issues:s.editorialIssues,zone:s.editorialZone,scale:s.editorialScale,model:s.editorialModelBox,copy:s.editorialLiveCopy,captions:s.captions.filter(c=>c.opacity>.05)})):check==='completeSections'?sections.filter(x=>!(x.exists&&x.visible&&x.reachable&&x.heading&&x.textLength>=45)):check==='visualQuality'?sections.filter(x=>!x.visualQuality?.ok):check==='sceneComponents'?(sceneComponentDiagnostics||{rows:[],carousel:false,story:false}):check==='serviceCards'?{distinctServiceCards,required:3,sections:serviceCardSections}:check==='heroPointer'?heroPointer:check==='responsiveNavigation'?responsiveNavigation.filter(x=>!x.ok):check==='photographicCoverage'?photoCoverage:check==='storyVisuals'?storyVisualLayouts.filter(s=>!s.ok):check==='heroFraming'?heroFraming:check==='heroCaptions'?filmSamples.map(s=>({fraction:s.fraction,viewportWidth:s.viewportWidth,viewportHeight:s.viewportHeight,captions:s.captions.filter(c=>c.opacity>.05)})):(check==='heroCTA'||check==='heroLayout')&&heroActions?heroActions:'Browser quality condition failed',
      repairCategory:check==='sceneComponents'?'source-structure':'targeted-diagnosis'
    }));
    report.checks.push({name,checks,pages,diagnostics,film:{enabled:isFilm,pinned:pinnedFilm,compact:compactFilm,smooth:smoothFilm,stableCamera,product:productFilm||directedFilm},metrics:result,sections,serviceCardSections,distinctServiceCards,navigation,heroFraming,heroObject,aboutMetrics,steps,filmSamples,heroFilmFailures,filmIdle,filmRelease,shortFilm,tabletFilm,heroActions,heroPointer,sceneDiagnostics,sceneComponentDiagnostics,storyVisualLayouts,photoCoverage,errors:errors.slice(0,20),missing:missing.slice(0,20),blocked:blocked.slice(0,20)});
    await context.close();
  }
} catch(error){report.error=String(error).slice(0,700);report.errorStage=stage;}
finally { if(browser) await browser.close().catch(error=>{if(!report.error){report.error=String(error).slice(0,700);report.errorStage='browser close';}}); }
finalizeAudit(report);
// A diagnostic-only report can guide repair but can never publish a site.
if(diagnosticOnly){report.passed=false;report.screenshotsComplete=false}
await writeFile(diagnosticOnly?'/report/diagnostic-report.json':'/report/quality-report.json',JSON.stringify(report,null,2));
console.log(JSON.stringify({passed:report.passed,functionalPassed:report.functionalPassed,screenshotsComplete:report.screenshotsComplete,screenshotFailures:report.screenshotFailures,missingScreenshots:report.missingScreenshots,unexpectedScreenshots:report.unexpectedScreenshots,duplicateScreenshots:report.duplicateScreenshots,navigationRuntime:report.navigationRuntime,checks:report.checks.map(({name,checks,pages,navigation})=>({name,checks,failed:Object.keys(checks||{}).filter(key=>checks[key]!==true),navigation,pages:pages?.map(p=>({file:p.file,passed:p.passed,failed:Object.keys(p.checks).filter(k=>!p.checks[k]),issues:p.issues}))})),error:report.error,errorStage:report.errorStage},null,2));
if(diagnosticOnly?!report.functionalPassed:!report.passed) process.exitCode=1;
