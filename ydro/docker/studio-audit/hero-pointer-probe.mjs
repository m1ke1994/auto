// Exercise the real primary model, independently of the scroll samples.
export async function probeHeroPointer(page,device){
  const selector='#home [data-tn-model][data-tn-model-role="primary"]';
  const details={ok:false,stage:'initial'};
  const snapshot=()=>page.locator(selector).evaluate(el=>({
    enabled:el.dataset.tnPointerEnabled,
    runtime:el.dataset.tnPointerRuntime,
    offset:(el.dataset.tnPointerOffset||'').split(',').map(Number),
    pose:el.dataset.tnModelMotionPose,
    progress:Number(el.dataset.tnCameraProgress),
    yaw:Number(el.dataset.tnObjectYaw),
    clipped:el.dataset.tnModelClipped,
    coverage:Number(el.dataset.tnModelCoverage),
    frames:Number(el.dataset.tnFrames),
    resizes:Number(el.dataset.tnModelBufferResizes),
    buffer:[el.querySelector('canvas')?.width,el.querySelector('canvas')?.height]
  }));
  const waitNeutral=enabled=>page.waitForFunction(({selector,enabled})=>{
    const el=document.querySelector(selector);
    return el?.dataset.tnPointerRuntime==='1'&&el.dataset.tnPointerEnabled===enabled&&el.dataset.tnPointerOffset==='0.0000,0.0000'&&el.dataset.tnModelState==='ready';
  },{selector,enabled},{timeout:10000});
  const clear=async()=>{await page.mouse.move(-5,-5);await page.evaluate(()=>window.dispatchEvent(new Event('blur')));};
  try{
    await clear();
    await page.emulateMedia({reducedMotion:'no-preference'});
    await page.evaluate(()=>{const root=document.querySelector('#home');window.scrollTo({top:scrollY+root.getBoundingClientRect().top,behavior:'instant'})});
    await waitNeutral(device==='desktop'?'true':'false');
    await page.waitForFunction(selector=>document.querySelector(selector)?.dataset.tnCameraProgress==='0.0000',selector,{timeout:10000});
    details.before=await snapshot();
    const screen=await page.locator('#home .tn-film-screen').boundingBox();
    if(!screen||screen.width<1||screen.height<1)throw Error('Missing visible film screen');
    details.stage='move';
    await page.mouse.move(screen.x+screen.width*.78,screen.y+screen.height*.63);
    if(device==='desktop'){
      await page.waitForFunction(selector=>{
        const el=document.querySelector(selector);
        return Number(el?.dataset.tnPointerOffset?.split(',')[0])>.1;
      },selector,{timeout:6000});
      details.active=await snapshot();
      const a=details.active,b=details.before;
      if(a.pose===b.pose||a.frames<=b.frames||a.clipped!=='false'||a.coverage<.55||a.coverage>.98||
        Math.abs(a.progress-b.progress)>.003||Math.abs(a.yaw-b.yaw)>.003||a.resizes!==b.resizes||
        String(a.buffer)!==String(b.buffer))throw Error('Pointer changed scroll, framing or buffer, or did not render');
      details.stage='return-after-inactivity';
      // Verify automatic return while the pointer stays still, not just blur.
      await waitNeutral('true');
      details.returned=await snapshot();
      if(details.returned.pose!==b.pose||details.returned.clipped!=='false')throw Error('Pointer did not restore the scroll pose');
      details.stage='idle';
      const frames=details.returned.frames;
      await page.waitForTimeout(500);
      if((await snapshot()).frames-frames>1)throw Error('Unexpected idle render loop');
    }else{
      await page.waitForTimeout(300);
      details.active=await snapshot();
      if(details.active.enabled!=='false'||details.active.offset.some(Boolean)||details.active.pose!==details.before.pose)throw Error('Narrow viewport responded to mouse');
    }
    details.stage='reduced-motion';
    await clear();
    await page.emulateMedia({reducedMotion:'reduce'});
    await waitNeutral('false');
    details.reduced=await snapshot();
    details.ok=true;details.stage='complete';
  }catch(error){details.reason=String(error).slice(0,350);}
  finally{
    await clear().catch(()=>{});
    await page.emulateMedia({reducedMotion:device==='desktop'?'no-preference':'reduce'}).catch(()=>{});
  }
  return details;
}
