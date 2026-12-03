// Exercise real primary model motion and capture the active frame atomically.
function pointerSnapshot(el){
  return {
    enabled:el.dataset.tnPointerEnabled,runtime:el.dataset.tnPointerRuntime,
    offset:(el.dataset.tnPointerOffset||'').split(',').map(Number),
    pose:el.dataset.tnModelMotionPose,progress:Number(el.dataset.tnCameraProgress),
    target:Number(el.dataset.tnModelTargetProgress),yaw:Number(el.dataset.tnObjectYaw),
    clipped:el.dataset.tnModelClipped,coverage:Number(el.dataset.tnModelCoverage),editorialScale:Number(el.dataset.tnEditorialScale||1),
    frames:Number(el.dataset.tnFrames),resizes:Number(el.dataset.tnModelBufferResizes),
    buffer:[el.querySelector('canvas')?.width,el.querySelector('canvas')?.height]
  };
}
export function activePointerFrameValid(a,b){
  return !!a.pose&&!!b.pose&&a.pose!==b.pose&&a.frames>b.frames&&a.enabled==='true'&&
    a.clipped==='false'&&Number.isFinite(a.coverage)&&a.coverage/(a.editorialScale||1)>=.55&&a.coverage<=.98&&
    Math.abs(a.progress-b.progress)<=.003&&Math.abs(a.yaw-b.yaw)<=.003&&
    a.resizes===b.resizes&&String(a.buffer)===String(b.buffer);
}
export async function probeHeroPointer(page,device){
  const selector='#home [data-tn-model][data-tn-model-role="primary"]';
  const details={ok:false,stage:'initial'};
  const snapshot=()=>page.locator(selector).evaluate(pointerSnapshot);
  const waitNeutral=enabled=>page.waitForFunction(({selector,enabled})=>{
    const el=document.querySelector(selector);
    return el?.dataset.tnPointerRuntime==='1'&&el.dataset.tnPointerEnabled===enabled&&el.dataset.tnPointerOffset==='0.0000,0.0000'&&el.dataset.tnModelState==='ready';
  },{selector,enabled},{timeout:15000});
  const clear=async()=>{await page.mouse.move(-5,-5);await page.evaluate(()=>window.dispatchEvent(new Event('blur')));};
  try{
    await clear();
    await page.emulateMedia({reducedMotion:'no-preference'});
    await page.evaluate(()=>{const root=document.querySelector('#home');window.scrollTo({top:scrollY+root.getBoundingClientRect().top,behavior:'instant'})});
    details.stage='neutral-at-start';
    await waitNeutral(device==='desktop'?'true':'false');
    await page.waitForFunction(selector=>{
      const el=document.querySelector(selector),p=Number(el?.dataset.tnCameraProgress),t=Number(el?.dataset.tnModelTargetProgress);
      return Math.abs(p)<=.003&&p===t;
    },selector,{timeout:15000});
    details.before=await snapshot();
    const screen=await page.locator('#home .tn-film-screen').boundingBox();
    if(!screen||screen.width<1||screen.height<1)throw Error('Missing visible film screen');
    details.stage='move';
    if(device==='desktop'){
      // A software-rendered frame can be slow. Move the real pointer again
      // at most twice, then sample a rendered active frame in one browser task.
      for(let attempt=0;attempt<3;attempt++){
        await page.mouse.move(screen.x+screen.width*(.78+attempt*.025),screen.y+screen.height*.63);
        const handle=await page.waitForFunction(({selector,before})=>{
          const el=document.querySelector(selector);
          const offset=(el?.dataset.tnPointerOffset||'').split(',').map(Number);
          if(!(offset[0]>.1&&Number(el.dataset.tnFrames)>before))return false;
          return {enabled:el.dataset.tnPointerEnabled,runtime:el.dataset.tnPointerRuntime,offset,
            pose:el.dataset.tnModelMotionPose,progress:Number(el.dataset.tnCameraProgress),
            target:Number(el.dataset.tnModelTargetProgress),yaw:Number(el.dataset.tnObjectYaw),
            clipped:el.dataset.tnModelClipped,coverage:Number(el.dataset.tnModelCoverage),editorialScale:Number(el.dataset.tnEditorialScale||1),
            frames:Number(el.dataset.tnFrames),resizes:Number(el.dataset.tnModelBufferResizes),
            buffer:[el.querySelector('canvas')?.width,el.querySelector('canvas')?.height]};
        },{selector,before:details.before.frames},{timeout:3500}).catch(()=>null);
        if(handle){details.active=await handle.jsonValue();await handle.dispose();break;}
      }
      if(!details.active||!activePointerFrameValid(details.active,details.before))throw Error('Pointer changed scroll, framing or buffer, or did not render');
      details.stage='return-after-inactivity';
      await waitNeutral('true');
      details.returned=await snapshot();
      if(details.returned.pose!==details.before.pose||details.returned.clipped!=='false')throw Error('Pointer did not restore the scroll pose');
      details.stage='idle';
      const frames=details.returned.frames;
      await page.waitForTimeout(500);
      if((await snapshot()).frames-frames>1)throw Error('Unexpected idle render loop');
    }else{
      await page.mouse.move(screen.x+screen.width*.78,screen.y+screen.height*.63);
      await page.waitForTimeout(300);
      details.active=await snapshot();
      if(details.active.enabled!=='false'||details.active.offset.some(Boolean)||details.active.pose!==details.before.pose)throw Error('Narrow viewport responded to mouse');
    }
    details.stage='reduced-motion';
    await clear();
    await page.emulateMedia({reducedMotion:'reduce'});
    await page.evaluate(()=>{const root=document.querySelector('#home');window.scrollTo({top:scrollY+root.getBoundingClientRect().top,behavior:'instant'})});
    await waitNeutral('false');
    details.reduced=await snapshot();
    details.ok=true;details.stage='complete';
  }catch(error){details.reason=String(error).slice(0,350);details.last=await snapshot().catch(()=>null);}
  finally{
    await clear().catch(()=>{});
    await page.emulateMedia({reducedMotion:device==='desktop'?'no-preference':'reduce'}).catch(()=>{});
  }
  return details;
}
