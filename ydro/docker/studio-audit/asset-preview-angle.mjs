// Do not reload large glTF assets just to change an already-loaded camera.
// Old candidate archives have no hook and retain the original navigation path.
export async function selectAssetAngle(page,origin,yaw,first){
  if(![45,135,225].includes(yaw))throw Error('Unsupported asset view');
  let reused=false,minFrames=0;
  if(!first){
    const changed=await page.evaluate(angle=>{
      const node=document.querySelector('[data-tn-model]');
      const frames=Number(node?.dataset.tnFrames||0);
      if(!node||typeof window.__tnAssetPreviewAngle!=='function')return {reused:false,frames:0};
      return {reused:window.__tnAssetPreviewAngle(angle)===true,frames};
    },yaw);
    reused=changed.reused;
    minFrames=reused?changed.frames:0;
  }
  if(!reused)await page.goto(origin+'/?yaw='+yaw,{waitUntil:'load',timeout:20000});
  await page.waitForFunction(({yaw,reused,minFrames})=>{
    const node=document.querySelector('[data-tn-model]');
    if(!node)return false;
    return node.dataset.tnModelState==='fallback'||
      (node.dataset.tnModelState==='ready'&&Number(node.dataset.tnFrames)>minFrames&&
        (!reused||node.dataset.tnAssetPreviewYaw===String(yaw)));
  },{yaw,reused,minFrames},{timeout:30000});
  return {reused,minFrames};
}
