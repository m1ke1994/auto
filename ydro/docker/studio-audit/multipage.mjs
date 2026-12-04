// Multipage browser gate. No external navigation or form submission.
import {probeResponsiveMenu,probeResponsiveMenuSizes} from './menu-probe.mjs';
export const VERSION=1;
const slugPattern=/^[a-z][a-z0-9-]{0,31}$/;
export function validatePageContract(raw){
  if(!raw||raw.version!==VERSION||!Array.isArray(raw.pages)||raw.pages.length<2||raw.pages.length>6)throw Error('Invalid multipage manifest');
  const slugs=new Set(),titles=new Set();
  for(const [i,p] of raw.pages.entries()){
    if(!p||typeof p.slug!=='string'||!slugPattern.test(p.slug)||typeof p.title!=='string'||p.title.trim().length<2||p.title.length>80||slugs.has(p.slug)||titles.has(p.title.toLowerCase()))throw Error('Invalid or duplicate page');
    if(i===0?(p.slug!=='home'||p.file!=='index.html'):(['index','home','assets','api','admin','tn-pages-contract'].includes(p.slug)||p.file!==p.slug+'.html'))throw Error('Invalid page path');
    slugs.add(p.slug);titles.add(p.title.toLowerCase());
  }
  return raw.pages;
}
export function localLink(raw,base,root){
  if(!raw||raw==='#')return null;
  let u;
  try{u=new URL(raw,base)}catch{return {invalid:true,raw}}
  if(!['http:','https:'].includes(u.protocol))return ['tel:','mailto:'].includes(u.protocol)?null:{invalid:true,raw};
  if(u.origin!==new URL(root).origin)return null;
  const prefix=new URL(root).pathname;
  if(!u.pathname.startsWith(prefix)||u.search)return {invalid:true,raw};
  const file=u.pathname.slice(prefix.length)||'index.html';
  let fragment;
  try{fragment=decodeURIComponent(u.hash.slice(1))}catch{return {invalid:true,raw}}
  return {file,fragment,raw};
}

export async function auditPages({page,root,pages,device,capture,errors,missing,blocked,contactContract,animatedNavigation=false}){
  const details=[], linkGraph=new Map(), identifiers=new Map(), titles=new Set();
  const urlFor=file=>new URL(file,root).href;
  const visibleNav=async(file)=>{
    const selector='header[data-tn-header] a[href],footer[data-tn-footer] a[href]';
    const links=page.locator(selector);
    for(let i=0;i<Math.min(await links.count(),100);i++){
      const link=links.nth(i);
      const value=localLink(await link.getAttribute('href'),page.url(),root);
      if(value?.file===file&&await link.isVisible())return link;
    }
    const toggle=page.locator('header[data-tn-header] button[data-tn-menu-toggle]');
    if(await toggle.count()===1&&await toggle.isVisible()){
      if(await toggle.getAttribute('aria-expanded')!=='true')await toggle.click({timeout:3000});
      for(let i=0;i<Math.min(await links.count(),100);i++){
        const link=links.nth(i);
        const value=localLink(await link.getAttribute('href'),page.url(),root);
        if(value?.file===file&&await link.isVisible())return link;
      }
    }
    return null;
  };
  for(const plan of pages){
    const row={slug:plan.slug,file:plan.file,checks:{},issues:[],carousels:[]};
    details.push(row);
    const start=[errors.length,missing.length,blocked.length];
    const fail=(check,message)=>{row.checks[check]=false;row.issues.push(message)};
    try{
      console.log('AUDIT_PAGE: '+device+' '+plan.file);
      const response=await page.goto(urlFor(plan.file),{waitUntil:'domcontentloaded',timeout:30000});
      row.checks.http=response?.ok()===true;
      await page.locator('main').waitFor({state:'visible',timeout:8000});
      await page.waitForTimeout(300);
      const info=await page.evaluate(()=>{
        const visible=e=>!!e&&e.getClientRects().length>0&&getComputedStyle(e).visibility!=='hidden'&&getComputedStyle(e).display!=='none';
        const main=document.querySelector('main');
        const scroll=document.scrollingElement;
        return {
          title:document.title.trim(),description:document.querySelector('meta[name=description]')?.content?.trim()||'',
          headings:[...(main?.querySelectorAll('h1')||[])].filter(visible).map(e=>e.innerText.trim()),
          text:(main?.innerText||'').trim().length,
          header:visible(document.querySelector('header[data-tn-header]')),
          footer:visible(document.querySelector('footer[data-tn-footer]')),
          ids:[...document.querySelectorAll('[id]')].map(e=>e.id),
          hrefs:[...document.querySelectorAll('a[href]')].map(e=>e.getAttribute('href')),
          layoutLinks:[...document.querySelectorAll('header[data-tn-header] a[href],footer[data-tn-footer] a[href]')].map(e=>e.getAttribute('href')),
          overflow:Math.max(0,scroll.scrollWidth-scroll.clientWidth),
          broken:[...document.images].filter(e=>e.complete&&!e.naturalWidth).map(e=>e.getAttribute('src')),
          secondary:main?.dataset.tnPageContent||'',
          contactKeys:[...document.querySelectorAll('footer [data-tn-contact]')].map(e=>e.dataset.tnContact)
        };
      });
      const {ids,hrefs,layoutLinks,...metrics}=info;
      row.metrics={...metrics,linkCount:hrefs.length,idCount:ids.length};
      row.checks.content=info.headings.length===1&&info.headings[0].length>=3&&info.text>=60&&(plan.slug==='home'||info.secondary===plan.slug);
      row.checks.metadata=!!info.title&&info.description.length>=10&&!titles.has(info.title)&&(plan.slug==='home'||info.title===plan.title);
      titles.add(info.title);
      row.checks.layout=info.header&&info.footer&&info.overflow<=2;
      row.checks.images=info.broken.length===0;
      row.checks.contacts=!contactContract||contactContract.every(x=>info.contactKeys.includes(x.key));
      row.checks.uniqueIds=new Set(info.ids).size===info.ids.length;
      identifiers.set(plan.file,new Set(info.ids));
      if(info.hrefs.length>200)fail('linkCount','Page exceeds 200-link audit bound');
      const refs=info.hrefs.slice(0,200).map(x=>localLink(x,page.url(),root)).filter(Boolean);
      linkGraph.set(plan.file,refs);
      const nav=info.layoutLinks.map(x=>localLink(x,page.url(),root)).filter(Boolean);
      row.checks.navigation=pages.every(p=>p.file===plan.file||nav.some(l=>l.file===p.file));
      if(animatedNavigation&&plan.slug!=='home'){
        row.responsiveNavigation=device==='mobile'?[await probeResponsiveMenu(page)]:await probeResponsiveMenuSizes(page,[{width:834,height:1112},{width:1366,height:1024}]);
        if(!row.responsiveNavigation.every(x=>x.ok))fail('responsiveNavigation',JSON.stringify(row.responsiveNavigation.filter(x=>!x.ok)).slice(0,800));
        else row.checks.responsiveNavigation=true;
      }
      if(plan.slug!=='home'){
        const badScroll=[];
        for(const fraction of [0,.5,1]){
          await page.evaluate(f=>{const el=document.scrollingElement;scrollTo({top:(el.scrollHeight-el.clientHeight)*f,behavior:'instant'})},fraction);
          await page.waitForTimeout(350);
          const layout=await page.evaluate(()=>{
            const root=document.scrollingElement;
            const record=e=>{
              const r=e.getBoundingClientRect(),s=getComputedStyle(e),p=e.parentElement;
              return {selector:e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+(typeof e.className==='string'&&e.className.trim()?'.'+e.className.trim().split(/\s+/).slice(0,3).join('.'):''),className:typeof e.className==='string'?e.className:'',parentSelector:p?(p.tagName.toLowerCase()+(p.id?'#'+p.id:'')):null,boundingClientRect:{left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height},computed:{width:s.width,minWidth:s.minWidth,maxWidth:s.maxWidth,position:s.position,transform:s.transform,display:s.display,flex:s.flex,gridTemplateColumns:s.gridTemplateColumns,overflowX:s.overflowX,whiteSpace:s.whiteSpace}};
            };
            const scrollers=[...document.querySelectorAll('body *')].filter(el=>{
              if(!el.getClientRects().length||!el.clientWidth||el.scrollWidth-el.clientWidth<=2)return false;
              const s=getComputedStyle(el);
              return ['auto','scroll'].includes(s.overflowX)&&s.scrollbarWidth!=='none'&&getComputedStyle(el,'::-webkit-scrollbar').display!=='none';
            }).slice(0,12).map(e=>({tag:e.tagName,id:e.id,width:e.clientWidth,scrollWidth:e.scrollWidth}));
            const overflow=Math.max(0,root.scrollWidth-root.clientWidth);
            const overflowCandidates=overflow>2?[...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&(r.left<-2||r.right>root.clientWidth+2)}).slice(0,20).map(record):[];
            return {viewportWidth:innerWidth,documentClientWidth:root.clientWidth,documentScrollWidth:root.scrollWidth,overflow,horizontalOverflow:overflow,scrollers,overflowCandidates,broken:[...document.images].filter(e=>e.complete&&!e.naturalWidth).map(e=>e.getAttribute('src'))};
          });
          if(layout.overflow>2||layout.scrollers.length||layout.broken.length)badScroll.push({fraction,...layout});
          await capture(page,device+'-page-'+plan.slug+'-'+Math.round(fraction*100)+'.png');
        }
        row.checks.scrollLayout=badScroll.length===0;
        row.scrollFailures=badScroll;
        const carousels=page.locator('[data-tn-carousel]');
        const count=await carousels.count();
        row.checks.carousels=count<=12;
        for(let i=0;i<Math.min(count,12);i++){
          const carousel=carousels.nth(i), track=carousel.locator('[data-tn-carousel-track]');
          const c={index:i,stage:'runtime',ok:false};
          row.carousels.push(c);
          try{
            if(await carousel.getAttribute('data-tn-carousel-runtime')!=='2')throw Error('Trusted carousel runtime missing');
            if(!await track.isVisible())throw Error('Carousel track missing');
            if(!await track.evaluate(e=>getComputedStyle(e).scrollbarWidth==='none'||getComputedStyle(e,'::-webkit-scrollbar').display==='none'))throw Error('Visible scrollbar');
            const slides=await carousel.locator('[data-tn-slide]').count();
            if(slides<1)throw Error('Empty carousel');
            if(slides>1){
              c.stage='next';
              await track.evaluate(e=>e.scrollTo({left:0,behavior:'instant'}));
              const active=n=>page.waitForFunction(({i,n})=>Number(document.querySelectorAll('[data-tn-carousel]')[i]?.dataset.tnActive)===n,{i,n},{timeout:5000});
              await active(0);
              await carousel.locator('[data-tn-carousel-next]').click({timeout:4000});
              await active(1);
              c.stage='previous';
              await carousel.locator('[data-tn-carousel-prev]').click({timeout:4000});
              await active(0);
              c.stage='wheel';
              await track.hover({timeout:4000});await page.mouse.wheel(0,180);await active(1);
            }
            c.ok=true;
          }catch(e){c.reason=String(e).slice(0,400);row.checks.carousels=false}
        }
        // Verify a real navigational click from home and back, not just direct URL.
        try{
          c: {
            await page.goto(urlFor('index.html'),{waitUntil:'load',timeout:30000});
            const forward=await visibleNav(plan.file);
            if(!forward){fail('navigationClick','No visible link from home');break c}
            await forward.click({timeout:5000});
            await page.waitForURL(u=>u.pathname===new URL(urlFor(plan.file)).pathname,{timeout:5000});
            const back=await visibleNav('index.html');
            if(!back){fail('navigationClick','No visible return link');break c}
            await back.click({timeout:5000});
            await page.waitForURL(u=>u.pathname===new URL(urlFor('index.html')).pathname,{timeout:5000});
            row.checks.navigationClick=true;
          }
        }catch(e){fail('navigationClick',String(e).slice(0,400))}
      }
    }catch(error){fail('pageLoad',String(error).slice(0,400))}
    row.errors=errors.slice(start[0],start[0]+20);
    row.missing=missing.slice(start[1],start[1]+20);
    row.blocked=blocked.slice(start[2],start[2]+20);
    row.checks.noJsErrors=errors.length===start[0];
    row.checks.noMissingAssets=missing.length===start[1];
    row.checks.noExternalRequests=blocked.length===start[2];
  }
  for(const row of details){
    const bad=(linkGraph.get(row.file)||[]).filter(l=>l.invalid||!identifiers.has(l.file)||(l.fragment&&!identifiers.get(l.file)?.has(l.fragment)));
    row.brokenLinks=bad.slice(0,20).map(l=>({...l,raw:String(l.raw||'').slice(0,240),fragment:l.fragment?.slice(0,160)}));
    row.checks.localLinks=linkGraph.has(row.file)&&bad.length===0;
    row.passed=Object.values(row.checks).every(v=>v===true);
    if(!row.passed)console.log('AUDIT_PAGE_FAILED: '+device+' '+row.file+' '+JSON.stringify({failed:Object.keys(row.checks).filter(k=>!row.checks[k]),issues:row.issues,brokenLinks:row.brokenLinks}));
  }
  return details;
}
