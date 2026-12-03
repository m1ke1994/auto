// The film intentionally hides its business actions in the opening beat.
// Inspect the actual revealed viewport, not a section sampled mid-transition
// or a copy layer left offscreen after carousel/story interaction.
export function inspectFilmActions(hero){
  const copy=hero.querySelector('.hero-content'), heading=copy?.querySelector('h1');
  const screen=hero.querySelector('.tn-film-screen');
  const rect=n=>{if(!n)return null;const r=n.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height};};
  const shown=n=>{
    if(!n||!n.getClientRects().length)return false;
    let alpha=1;
    for(let p=n;p;p=p.parentElement){
      const s=getComputedStyle(p);alpha*=Number(s.opacity);
      if(s.display==='none'||s.visibility==='hidden'||s.visibility==='collapse'||p.inert)return false;
    }
    const r=rect(n);return alpha>=.95&&r.width>0&&r.height>0;
  };
  const within=(a,b)=>!!a&&!!b&&a.left>=b.left-2&&a.right<=b.right+2&&a.top>=b.top-2&&a.bottom<=b.bottom+2;
  const viewport={left:0,top:0,right:document.documentElement.clientWidth,bottom:innerHeight};
  const cr=rect(copy),hr=rect(heading),sr=rect(screen);
  const css=n=>{if(!n)return null;const s=getComputedStyle(n);return Object.fromEntries(['height','minHeight','maxHeight','display','position','gridTemplateRows','gridRow','alignSelf','justifyContent','paddingTop','paddingBottom','overflow','zIndex','pointerEvents'].map(k=>[k,s[k]??null]))};
  const caption=hero.querySelector('.tn-film-captions');
  const links=[...(copy?.querySelectorAll('a[href^="#"]')||[])].map(a=>{
    const href=a.getAttribute('href'), id=href.slice(1);
    const target=/^[a-z][a-z0-9-]{0,47}$/.test(id)&&id!=='home'?document.getElementById(id):null;
    const valid=!!target&&target.matches('main section[data-tn-section]')&&target.dataset.tnSection===id;
    const box=rect(a),visible=shown(a)&&a.innerText.trim().length>=2;
    const inside=within(box,cr)&&within(box,sr)&&within(box,viewport);
    const top=inside?document.elementFromPoint((box.left+box.right)/2,(box.top+box.bottom)/2):null;
    const hit=!!top&&(top===a||a.contains(top))&&getComputedStyle(a).pointerEvents!=='none';
    return {href,valid,visible,inside,hit,box,blocker:top&&!hit?{tag:top.tagName||'',id:top.id||'',className:typeof top.className==='string'?top.className.slice(0,100):''}:null};
  });
  const primary=links.filter(x=>x.valid&&x.visible);
  const headingOk=shown(heading)&&heading.innerText.trim().length>=3&&within(hr,cr)&&within(hr,sr)&&within(hr,viewport);
  return {cta:primary.some(x=>x.visible&&x.inside&&x.hit),layout:headingOk&&primary.length>0&&primary.every(x=>x.visible&&x.inside),headingOk,copy:cr,heading:hr,screen:sr,links,viewport,copyStyle:css(copy),screenStyle:css(screen),captionStyle:css(caption),captionBox:rect(caption),progress:hero.querySelector('[data-tn-model-role="primary"]')?.dataset.tnCameraProgress,actions:hero.dataset.tnFilmActions};
}
export async function probeFilmActions(page,device){
  let details={cta:false,layout:false,stage:'reveal'};
  try{
    await page.emulateMedia({reducedMotion:'no-preference'});
    await page.evaluate(()=>{
      const root=document.querySelector('#home'),r=root.getBoundingClientRect();
      window.scrollTo({top:scrollY+r.top+Math.max(0,r.height-innerHeight)*.75,behavior:'instant'});
    });
    // Do not wait on link visibility: a real missing or hidden CTA must be
    // diagnosed, not mistaken for a slow renderer.
    await page.waitForFunction(()=>{
      const root=document.querySelector('#home'),host=root?.querySelector('[data-tn-model-role="primary"]');
      const p=Number(host?.dataset.tnCameraProgress),target=Number(host?.dataset.tnModelTargetProgress??host?.dataset.tnCameraProgress);
      return host?.dataset.tnModelState==='ready'&&Math.abs(p-.75)<=.003&&Math.abs(p-target)<=.001&&Number(root.dataset.tnFilmActions)>=.99;
    },{},{timeout:12000});
    details={...await page.locator('#home').evaluate(inspectFilmActions),stage:'revealed'};
  }catch(error){details.reason=String(error).slice(0,350);}
  finally{
    await page.emulateMedia({reducedMotion:device==='desktop'?'no-preference':'reduce'}).catch(()=>{});
  }
  return details;
}
