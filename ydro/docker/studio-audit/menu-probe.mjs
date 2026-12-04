export async function probeMenu(toggle, readState, initial) {
  const click = async () => {
    await toggle.click({timeout:3000});
    await toggle.page().waitForTimeout(350);
    return readState();
  };
  if (initial !== 'true' && initial !== 'false') throw Error('Mobile menu toggle has no explicit aria-expanded state');
  if (initial === 'true') await click();
  const opened = await click();
  const closed = await click();
  return {opened, closed};
}


// Actual click and transition events, not a check of CSS declarations alone.
// Keep the original probeMenu export for legacy reports and tests.
export async function probeResponsiveMenu(page){
  const read=()=>page.evaluate(()=>{
    const header=document.querySelector('header[data-tn-header]'),nav=header?.querySelector('nav[data-tn-mobile-nav]'),toggle=header?.querySelector('button[data-tn-menu-toggle]');
    const visible=e=>!!e&&e.getClientRects().length>0&&getComputedStyle(e).visibility==='visible'&&Number(getComputedStyle(e).opacity)>.95;
    const rect=nav?.getBoundingClientRect(),links=[...(nav?.querySelectorAll('a[href]')||[])],first=links[0];
    const hit=e=>{if(!e)return false;const r=e.getBoundingClientRect(),target=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return !!target&&e.contains(target)};
    return {width:innerWidth,height:innerHeight,runtime:toggle?.dataset.tnMenuRuntime||null,header:visible(header),toggleVisible:visible(toggle),toggleHit:hit(toggle),toggleCount:header?.querySelectorAll('button[data-tn-menu-toggle]').length||0,icon:toggle?.querySelectorAll('.tn-menu-icon>i').length||0,
      expanded:toggle?.getAttribute('aria-expanded'),controls:!!nav?.id&&toggle?.getAttribute('aria-controls')===nav.id,hidden:nav?.getAttribute('aria-hidden'),inert:!!nav?.inert,
      navVisible:visible(nav),links:links.length,visibleLinks:links.filter(visible).length,firstHit:hit(first),panelInside:!!rect&&rect.left>=-2&&rect.right<=innerWidth+2&&rect.top>=-2&&rect.bottom<=innerHeight+2,scrollable:!!nav&&nav.scrollHeight>nav.clientHeight,overflow:document.documentElement.scrollWidth-document.documentElement.clientWidth};
  });
  const result={viewport:page.viewportSize(),ok:false};
  const toggle=page.locator('header[data-tn-header] button[data-tn-menu-toggle]');
  try{
    await toggle.waitFor({state:'visible',timeout:2000});
    if(await toggle.getAttribute('aria-expanded')==='true'){await toggle.click({timeout:2000});await page.waitForTimeout(300);}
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
    const {opened,closed}=await probeMenu(toggle,read,'false');
    result.opened=opened;result.closed=closed;
    result.animation=await page.evaluate(()=>window.__tnMenuTransitionProbe);
    result.reducedMotion=reduced;
    result.ok=opened.expanded==='true'&&opened.hidden==='false'&&!opened.inert&&opened.navVisible&&opened.visibleLinks===opened.links&&opened.firstHit&&opened.panelInside&&opened.overflow<=2&&closed.expanded==='false'&&closed.hidden==='true'&&closed.inert&&!closed.navVisible&&closed.visibleLinks===0&&
      (reduced?(result.animation.nav===0&&result.animation.links===0):(result.animation.nav>=2&&result.animation.links>=2));
    if(!result.ok)result.error='Menu visibility, geometry, animation or accessibility contract failed';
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
