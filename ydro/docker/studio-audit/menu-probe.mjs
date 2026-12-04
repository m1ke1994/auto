export async function probeMenu(toggle, readState, initial, settle) {
  const click = async (expected) => {
    await toggle.click({timeout:3000});
    if(settle)await settle(expected);
    else {
      // A time delay is not evidence that the browser has painted the state.
      const deadline=Date.now()+6000;
      do {
        const state=await readState();
        if(state.expanded===expected&&state.allLinks===(expected==='true'))return state;
        if(Date.now()>=deadline)return state;
        await toggle.page().waitForTimeout(50);
      }while(true);
    }
    return readState();
  };
  if (initial !== 'true' && initial !== 'false') throw Error('Mobile menu toggle has no explicit aria-expanded state');
  if (initial === 'true') await click('false');
  const opened = await click('true');
  const closed = await click('false');
  return {opened, closed};
}

// Run inside the actual browser. Wait for the final computed state and for
// the relevant finite CSS transitions, not elapsed wall time alone.
export function menuSettled(expected){
  const header=document.querySelector('header[data-tn-header]'),nav=header?.querySelector('nav[data-tn-mobile-nav]'),toggle=header?.querySelector('button[data-tn-menu-toggle]');
  if(!nav||!toggle||toggle.getAttribute('aria-expanded')!==expected)return false;
  const open=expected==='true',links=[...nav.querySelectorAll('a[href]')];
  if(!links.length||nav.getAttribute('aria-hidden')!==String(!open)||nav.inert===open)return false;
  const ns=getComputedStyle(nav);
  const visible=e=>e.getClientRects().length>0&&getComputedStyle(e).visibility==='visible'&&Number(getComputedStyle(e).opacity)>.95;
  if(open?(!visible(nav)||!links.every(visible)):(ns.visibility!=='hidden'||Number(ns.opacity)>.01||links.some(visible)))return false;
  return ![nav,...links].some(el=>el.getAnimations().some(a=>
    ['opacity','transform','visibility'].includes(a.transitionProperty)&&
    (a.pending||a.playState==='running')));
}


// Actual click and transition events, not a check of CSS declarations alone.
// Keep the original probeMenu export for legacy reports and tests.
export async function probeResponsiveMenu(page){
  const read=()=>page.evaluate(()=>{
    const header=document.querySelector('header[data-tn-header]'),nav=header?.querySelector('nav[data-tn-mobile-nav]'),toggle=header?.querySelector('button[data-tn-menu-toggle]');
    const visible=e=>!!e&&e.getClientRects().length>0&&getComputedStyle(e).visibility==='visible'&&Number(getComputedStyle(e).opacity)>.95;
    const rect=nav?.getBoundingClientRect(),links=[...(nav?.querySelectorAll('a[href]')||[])],first=links[0];
    const hit=e=>{if(!e)return false;const r=e.getBoundingClientRect(),target=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return !!target&&e.contains(target)};
    const root=document.documentElement,overflow=Math.max(0,root.scrollWidth-root.clientWidth);
    const candidates=overflow>2?[...document.querySelectorAll('body *')].filter(e=>{
      const b=e.getBoundingClientRect();
      if(!b.width||!b.height||e.closest('[data-tn-carousel-track]')||!(b.right>root.clientWidth+2||b.left<-2))return false;
      for(let p=e.parentElement;p&&p!==document.body;p=p.parentElement)if(getComputedStyle(p).overflowX!=='visible')return false;
      return true;
    }).map(e=>{const b=e.getBoundingClientRect(),s=getComputedStyle(e),parent=e.parentElement?.getBoundingClientRect();return {
      tag:e.tagName.toLowerCase(),id:e.id||'',className:typeof e.className==='string'?e.className.slice(0,100):'',
      section:e.closest('[data-tn-section]')?.getAttribute('data-tn-section')||(e.closest('header')?'header':e.closest('footer')?'footer':''),
      left:Math.round(b.left),right:Math.round(b.right),width:Math.round(b.width),parentWidth:Math.round(parent?.width||0),
      cssWidth:s.width,minWidth:s.minWidth,maxWidth:s.maxWidth,marginLeft:s.marginLeft,marginRight:s.marginRight,
      transform:s.transform.slice(0,120),position:s.position,
      excess:Math.round(Math.max(b.right-root.clientWidth,-b.left,0))
    }}).sort((a,b)=>b.excess-a.excess).slice(0,6):[];
    return {width:innerWidth,height:innerHeight,runtime:toggle?.dataset.tnMenuRuntime||null,header:visible(header),toggleVisible:visible(toggle),toggleHit:hit(toggle),toggleCount:header?.querySelectorAll('button[data-tn-menu-toggle]').length||0,icon:toggle?.querySelectorAll('.tn-menu-icon>i').length||0,
      expanded:toggle?.getAttribute('aria-expanded'),controls:!!nav?.id&&toggle?.getAttribute('aria-controls')===nav.id,hidden:nav?.getAttribute('aria-hidden'),inert:!!nav?.inert,
      navVisible:visible(nav),links:links.length,visibleLinks:links.filter(visible).length,firstHit:hit(first),
      linkStates:links.map((a,index)=>{const s=getComputedStyle(a);return {index:index+1,href:(a.getAttribute('href')||'').slice(0,100),visible:visible(a),opacity:Number(s.opacity),visibility:s.visibility,display:s.display}}),
      navOpacity:nav?Number(getComputedStyle(nav).opacity):null,
      panelInside:!!rect&&rect.left>=-2&&rect.right<=innerWidth+2&&rect.top>=-2&&rect.bottom<=innerHeight+2,scrollable:!!nav&&nav.scrollHeight>nav.clientHeight,overflow,overflowCandidates:candidates};
  });
  const result={viewport:page.viewportSize(),ok:false,settleTimeouts:[]};
  const settle=async expected=>{
    try{await page.waitForFunction(menuSettled,expected,{timeout:6000});}
    catch(error){result.settleTimeouts.push({expected,error:String(error).slice(0,160)});}
  };
  const toggle=page.locator('header[data-tn-header] button[data-tn-menu-toggle]');
  try{
    await toggle.waitFor({state:'visible',timeout:6000});
    if(await toggle.getAttribute('aria-expanded')==='true')await toggle.click({timeout:2000});
    await settle('false');
    const initial=await read();result.initial=initial;
    if(!(initial.header&&initial.runtime==='2'&&initial.toggleCount===1&&initial.toggleVisible&&initial.toggleHit&&initial.icon===3&&initial.controls&&initial.expanded==='false'&&initial.hidden==='true'&&initial.inert&&!initial.navVisible&&initial.links>0))throw Error('Required collapsed burger missing or inaccessible');
    const reduced=await page.evaluate(()=>matchMedia('(prefers-reduced-motion: reduce)').matches);
    await page.evaluate(()=>{
      const nav=document.querySelector('nav[data-tn-mobile-nav]');
      window.__tnMenuTransitionProbe={nav:0,links:0};
      nav.addEventListener('transitionrun',e=>{
        if(e.propertyName!=='opacity')return;
        if(e.target===nav)window.__tnMenuTransitionProbe.nav++;
        else if(e.target.matches('a[href]'))window.__tnMenuTransitionProbe.links++;
      },{signal:(window.__tnMenuProbeController=new AbortController()).signal});
    });
    const {opened,closed}=await probeMenu(toggle,read,'false',settle);
    result.opened=opened;result.closed=closed;
    result.animation=await page.evaluate(()=>window.__tnMenuTransitionProbe);
    result.reducedMotion=reduced;
    const conditions={
      settled:result.settleTimeouts.length===0,
      openState:opened.expanded==='true'&&opened.hidden==='false'&&!opened.inert,
      visiblePanel:opened.navVisible,
      allLinksVisible:opened.visibleLinks===opened.links&&opened.links>0,
      clickable:opened.firstHit,
      panelGeometry:opened.panelInside,
      pageOverflow:initial.overflow<=2&&opened.overflow<=2&&closed.overflow<=2,
      closedState:closed.expanded==='false'&&closed.hidden==='true'&&closed.inert&&!closed.navVisible&&closed.visibleLinks===0,
      animation:reduced?(result.animation.nav===0&&result.animation.links===0):(result.animation.nav>=2&&result.animation.links>=2)
    };
    result.failedConditions=Object.keys(conditions).filter(k=>!conditions[k]);
    result.ok=result.failedConditions.length===0;
    if(!result.ok)result.error='Menu contract failed: '+result.failedConditions.join(', ');
  }catch(error){result.error=String(error).slice(0,240);}
  finally{
    await page.evaluate(()=>{window.__tnMenuProbeController?.abort();delete window.__tnMenuProbeController;delete window.__tnMenuTransitionProbe;}).catch(()=>{});
    if(await toggle.count()===1&&await toggle.getAttribute('aria-expanded')==='true')await toggle.click({timeout:1000}).catch(()=>{});
  }
  return result;
}
export async function probeResponsiveMenuSizes(page,sizes){
  const original=page.viewportSize(),results=[];
  try{
    for(const viewport of sizes){
      await page.setViewportSize(viewport);
      await page.evaluate(()=>scrollTo({top:0,behavior:'instant'}));
      await page.waitForTimeout(300);
      results.push(await probeResponsiveMenu(page));
    }
  }finally{if(original){await page.setViewportSize(original);await page.waitForTimeout(300);}}
  return results;
}
