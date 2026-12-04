<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { MOTION_PRESETS, LIGHTING_PRESETS, presetShots, heroMotionShots, cameraTrackProgress, heroFilmProgress, pinnedFilmFrame, centeredViewOffset, clampFilmCompositionShift, smoothScrollProgress, scrollFrameElapsed, modelPixelRatio, needsTransformPin, stableFilmCameraTrack, filmCameraDistance, filmCameraPose, filmCaptionOpacity, resolvedFilmDirection, filmPointerTarget, easeFilmPointer, filmPointerOrbit, filmAtmosphere, editorialFrame, editorialProjectionShift, premiumProductFrame, staticProductZoom, centeredFilmZoom, directorPoints, directorFocus, directorReframe } from '../cinematic-motion.js'

const props = defineProps({
  modelPath: { type: String, required: true },
  label: { type: String, required: true },
  shots: { type: Array, default: () => [] },
  exposure: { type: Number, default: 1.1 },
  accent: { type: String, default: '#d6b48a' },
  ground: { type: Boolean, default: true },
  motionPreset: { type: String, default: 'custom' },
  openingYaw: { type: Number, default: 50 },
  motionStrength: { type: Number, default: 1 },
  lighting: { type: String, default: 'studio' },
  modelRole: { type: String, default: 'primary' }
})
const motionName = MOTION_PRESETS.includes(props.motionPreset) ? props.motionPreset : 'custom'
const role = props.modelRole === 'accent' ? 'accent' : 'primary'
const lightingName = Object.hasOwn(LIGHTING_PRESETS,props.lighting) ? props.lighting : 'studio'
const lighting = LIGHTING_PRESETS[lightingName]
const host = ref(null)
const state = ref('loading')
const defaults = [
  { at: 0, yaw: 50, pitch: 12, distance: 1.0, target: [0,0,0] },
  { at: .45, yaw: -38, pitch: 8, distance: .92, target: [0,.05,0] },
  { at: .76, yaw: -95, pitch: 18, distance: .82, target: [0,.08,0] },
  { at: 1, yaw: -142, pitch: 14, distance: 1.04, target: [0,0,0] }
]
const finite = (n, fallback) => typeof n === 'number' && Number.isFinite(n) ? n : fallback
const clamp = (n, lo, hi) => Math.max(lo, Math.min(hi,n))
function normalizedShots() {
  const preset = presetShots(motionName,props.openingYaw,props.motionStrength)
  const source = props.shots.length >= 2 && props.shots.length <= 8 ? props.shots : (preset.length ? preset : defaults)
  const list=source.map((s,i)=>({
    at:clamp(finite(s?.at,i/(source.length-1)),0,1),
    yaw:clamp(finite(s?.yaw,38),-720,720),
    pitch:clamp(finite(s?.pitch,12),-50,65),
    distance:clamp(finite(s?.distance,1),.72,1.35),
    target:[0,1,2].map(j=>clamp(finite(s?.target?.[j],0),-.45,.45)),
    modelYaw:clamp(finite(s?.modelYaw,0),-720,720),
    lift:clamp(finite(s?.lift,0),-.12,.12),
    light:clamp(finite(s?.light,0),-90,90)
  })).sort((a,b)=>a.at-b.at)
  if(list[0].at>0) list.unshift({...list[0],at:0})
  if(list.at(-1).at<1) list.push({...list.at(-1),at:1})
  return list
}
let renderer, scene, camera, model, env, pmrem, observer, intersection, raf=0, disposed=false
let visible=true, motionQuery, current=0, radius=1, frameCount=0, shots, primaryHero=false
let corners=[], bounds, groundPlane, keyLight, modelPivot, filmRoot, pinnedFrame, filmTurn=360, filmDirection='legacy'
let filmScreen, filmActions, filmCaptions=[], smoothFilm=false, transformPin=false, modelSize
let renderWidth=0,renderHeight=0,renderRatio=0,lastRendered=null,lastFrameTime=null,resizeCount=0
let chapter, header, cameraTrack, contactTexture
let directorPlan=null
let assetPreviewYaw=null
let stableCamera=false, filmKeyBase=0, premiumRim=null, premiumRimBase=0, premiumFill=null, premiumFillBase=0
let pointerQuery, pointerTimer=0, pointerTarget=[0,0], pointerCurrent=[0,0], lastPointer=[0,0]
let pointerCapable=false
const filmValues=new Map()
function filmStyle(key,value) {
  if(filmValues.get(key)===value)return
  filmRoot.style.setProperty(key,value)
  filmValues.set(key,value)
}
function filmData(key,value) {
  if(filmRoot.dataset[key]!==value)filmRoot.dataset[key]=value
}
function updatePinMode() {
  if(!smoothFilm)return
  const modes=[]
  for(let n=filmRoot.parentElement;n&&n!==document.body&&n!==document.documentElement;n=n.parentElement){
    modes.push(getComputedStyle(n).overflowY)
  }
  transformPin=needsTransformPin(modes)
  filmData('tnFilmPin',transformPin?'transform':'native')
}
function pointerEnabled(){
  return Boolean(pointerCapable&&pointerQuery?.matches&&!motionQuery?.matches&&innerWidth>760&&!document.hidden)
}
function resetPointer(){
  clearTimeout(pointerTimer);pointerTimer=0
  pointerTarget=[0,0]
  schedule()
}
function movePointer(event){
  // The background is deliberately pointer-events:none. Test screen bounds
  // instead of requiring a hit on the canvas or its DOM descendants.
  if(event.pointerType!=='mouse'||!pointerEnabled()||header?.contains(event.target)){
    if(pointerTarget.some(Boolean))resetPointer()
    return
  }
  const rect=filmScreen.getBoundingClientRect()
  if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom){
    if(pointerTarget.some(Boolean))resetPointer()
    return
  }
  pointerTarget=filmPointerTarget(event.clientX,event.clientY,rect)
  clearTimeout(pointerTimer)
  pointerTimer=setTimeout(resetPointer,2500)
  schedule()
}
function leavePointer(event){if(!event.relatedTarget)resetPointer()}
function pointerPreferenceChanged(){resetPointer()}
const yAxis=new THREE.Vector3(0,1,0)
function disposeModel(root) {
  const geometries=new Set(), materials=new Set(), textures=new Set()
  root?.traverse(o=>{
    if(o.geometry) geometries.add(o.geometry)
    for(const m of Array.isArray(o.material)?o.material:[o.material]){
      if(!m) continue
      materials.add(m)
      for(const v of Object.values(m)) if(v?.isTexture) textures.add(v)
    }
  })
  geometries.forEach(g=>g.dispose())
  textures.forEach(t=>t.dispose())
  materials.forEach(m=>m.dispose())
}
function cleanup() {
  cancelAnimationFrame(raf); raf=0
  observer?.disconnect(); intersection?.disconnect()
  window.removeEventListener('scroll',schedule)
  window.removeEventListener('resize',resize)
  motionQuery?.removeEventListener('change',schedule)
  clearTimeout(pointerTimer);pointerTimer=0
  pointerQuery?.removeEventListener('change',pointerPreferenceChanged)
  motionQuery?.removeEventListener('change',pointerPreferenceChanged)
  window.removeEventListener('pointermove',movePointer,true)
  window.removeEventListener('pointerout',leavePointer)
  window.removeEventListener('blur',resetPointer)
  document.removeEventListener('visibilitychange',pointerPreferenceChanged)
  disposeModel(model); model=null
  if(groundPlane){groundPlane.geometry.dispose();groundPlane.material.dispose();groundPlane=null}
  contactTexture?.dispose(); contactTexture=null
  keyLight?.shadow?.dispose()
  env?.dispose(); pmrem?.dispose()
  if(renderer){
    renderer.domElement.removeEventListener('webglcontextlost',lost)
    renderer.dispose()
    renderer.domElement.remove()
    renderer=null
  }
}
let loadStage='initializing'
function fail(reason=loadStage) {
  if(host.value) host.value.dataset.tnModelFailure=reason
  if(filmRoot){filmRoot.dataset.tnFilmFallback='true';filmRoot.dataset.tnFilmPhase='reveal';filmRoot.style.setProperty('--tn-film-reveal','1');for(const key of ['title','description','actions'])filmRoot.style.setProperty('--tn-film-'+key,'1');for(const caption of filmRoot.querySelectorAll('[data-tn-film-caption]')){caption.style.opacity='1';caption.style.transform='none';caption.removeAttribute('aria-hidden');caption.inert=false}const actions=filmRoot.querySelector('.hero-actions');if(actions)actions.inert=false}
  state.value='fallback'; cleanup()
}
function lost(e) { e.preventDefault(); fail('webgl-context-lost') }
function resize() {
  if(!renderer || !host.value) return
  updatePinMode()
  const w=Math.max(1,host.value.clientWidth), h=Math.max(1,host.value.clientHeight)
  const ratio=Math.min(modelPixelRatio(w,h,window.devicePixelRatio||1,innerWidth<=760),stableCamera?Math.sqrt((innerWidth<=760?750000:1250000)/(w*h)):Infinity)
  if(w!==renderWidth||h!==renderHeight||ratio!==renderRatio){
    renderWidth=w;renderHeight=h;renderRatio=ratio
    // setDrawingBufferSize changes the GPU buffer once, without changing CSS.
    renderer.setDrawingBufferSize(w,h,ratio)
    camera.aspect=w/h; camera.updateProjectionMatrix()
    lastRendered=null
    cameraTrack=null
    host.value.dataset.tnModelBufferResizes=String(++resizeCount)
    host.value.dataset.tnModelPixelRatio=ratio.toFixed(3)
  }
  schedule()
}
function schedule() { if(!disposed && renderer && !raf) raf=requestAnimationFrame(draw) }
// Only the trusted, reduced-motion asset preview can request fixed-angle frames.
function setAssetPreviewYaw(angle){
  if(![45,135,225].includes(angle)||filmRoot||!motionQuery?.matches||
     props.label!=='Asset preview'||!host.value?.closest('main[data-tn-asset-preview]')||
     state.value!=='ready'||!renderer||!shots)return false
  assetPreviewYaw=angle
  shots=shots.map(shot=>({...shot,yaw:angle}))
  lastRendered=null
  schedule()
  return true
}
defineExpose({setAssetPreviewYaw})
function draw(timestamp) {
  raf=0
  try { renderFrame(timestamp) } catch { fail('render-frame') }
}
function renderFrame(timestamp) {
  if(!renderer || !model || !host.value) return
  if(!visible&&!filmRoot){lastFrameTime=null;return}
  // Read layout once, before writes. The film height is CSS-owned (stable svh).
  const rect=chapter.getBoundingClientRect()
  const fullFilm=filmRoot?.dataset.tnFilmVersion==='2'
  let targetProgress=0
  let staticFilm=motionQuery.matches
  let inView=visible
  if(fullFilm){
    const viewport=Math.max(1,smoothFilm?renderHeight:innerHeight)
    pinnedFrame=pinnedFilmFrame(rect.top,rect.height,viewport,filmTurn,filmRoot.dataset.tnFilmPace==='compact')
    targetProgress=staticFilm?0:pinnedFrame.motion
    // Native sticky owns the pin; only an incompatible ancestor uses a compositor transform.
    if(!smoothFilm||transformPin)filmStyle('--tn-film-offset',(staticFilm?0:pinnedFrame.offset)+'px')
    inView=rect.bottom>0&&rect.top<innerHeight
  } else if(filmRoot){
    const film=heroFilmProgress(rect.top,rect.height,innerHeight)
    staticFilm=staticFilm||matchMedia('(max-height: 600px)').matches
    targetProgress=staticFilm?0:film.motion
    const reveal=staticFilm?1:film.reveal
    filmStyle('--tn-film-reveal',reveal.toFixed(4))
    filmData('tnFilmReveal',reveal.toFixed(4))
    filmData('tnFilmPhase',reveal<.05?'opening':'reveal')
    inView=rect.bottom>0&&rect.top<innerHeight
  } else {
    const headerPosition=primaryHero&&header?getComputedStyle(header).position:''
    const inset=['sticky','fixed'].includes(headerPosition)?clamp(header.getBoundingClientRect().bottom,0,innerHeight*.2):0
    targetProgress=staticFilm?0:primaryHero?cameraTrackProgress(rect.top,rect.height,innerHeight,chapter!==host.value,inset):clamp(-rect.top/Math.max(innerHeight*.4,rect.height-innerHeight*.35),0,1)
  }
  if(!inView){current=targetProgress;lastFrameTime=null;clearTimeout(pointerTimer);pointerTimer=0;pointerTarget=[0,0];pointerCurrent=[0,0];return}
  const elapsed=scrollFrameElapsed(lastFrameTime,timestamp)
  current=staticFilm||lastRendered===null?targetProgress:smoothScrollProgress(current,targetProgress,elapsed)
  const premiumFilm=fullFilm&&!staticFilm&&filmDirection==='compact-product'&&filmRoot.dataset.tnFilmPremium==='1'&&filmRoot.dataset.tnFilmEditorial==='1'&&matchMedia('(min-width:1200px) and (min-height:700px) and (min-aspect-ratio:3/2)').matches
  if(fullFilm){
    filmData('tnPremiumLayout',premiumFilm?'1':'0')
    const displayFrame=pinnedFilmFrame(-current,2,1,filmTurn,filmRoot.dataset.tnFilmPace==='compact')
    if(filmRoot.dataset.tnFilmExperience==='1'){
      const a=filmAtmosphere(current,filmDirection,staticFilm)
      for(const [key,value] of Object.entries(a)){
        if(key!=='phase')filmStyle('--tn-exp-'+key,value.toFixed(4)+(key==='x'||key==='y'||key==='drift'||key==='sweepX'?'%':''))
      }
      filmData('tnExperiencePhase',String(a.phase))
    }
    for(const key of ['title','description','actions']){
      const value=(staticFilm||(premiumFilm&&key!=='actions')?1:displayFrame[key]).toFixed(4)
      filmStyle('--tn-film-'+key,value)
      filmData('tnFilm'+key[0].toUpperCase()+key.slice(1),value)
    }
    for(const caption of filmCaptions){
      if(staticFilm){
        caption.style.opacity=''
        caption.style.transform=''
        caption.removeAttribute('aria-hidden')
        delete caption.dataset.tnFilmOpacity
        if(caption.inert)caption.inert=false
        continue
      }
      const alpha=filmCaptionOpacity(displayFrame.progress,Number(caption.dataset.tnFilmStart),Number(caption.dataset.tnFilmEnd),filmDirection==='legacy'?.025:(Number(caption.dataset.tnFilmEnd)-Number(caption.dataset.tnFilmStart))*.2)
      const opacity=alpha.toFixed(4)
      if(caption.dataset.tnFilmOpacity!==opacity){
        caption.style.opacity=opacity
        caption.style.transform='translate3d(0,'+(12*(1-alpha)).toFixed(2)+'px,0)'
        caption.dataset.tnFilmOpacity=opacity
      }
      const hidden=alpha<.05
      if(caption.getAttribute('aria-hidden')!==String(hidden))caption.setAttribute('aria-hidden',String(hidden))
      if(caption.inert!==hidden)caption.inert=hidden
    }
    if(filmActions){
      const inert=!staticFilm&&displayFrame.actions<.05
      if(filmActions.inert!==inert)filmActions.inert=inert
    }
    filmData('tnFilmReveal',String(staticFilm||premiumFilm?1:displayFrame.title))
    filmData('tnFilmPhase',staticFilm||premiumFilm||displayFrame.title>.01?'reveal':'opening')
    filmStyle('--tn-premium-progress',(current*100).toFixed(2)+'%')
  }
  const enabled=pointerEnabled()&&!staticFilm
  if(!enabled){pointerTarget=[0,0];pointerCurrent=[0,0]}
  else pointerCurrent=pointerCurrent.map((v,i)=>easeFilmPointer(v,pointerTarget[i],elapsed))
  const settling=current!==targetProgress||pointerCurrent.some((v,i)=>v!==pointerTarget[i])
  // One shared render loop for both scroll and pointer, exact idle endpoints.
  lastFrameTime=settling?timestamp:null
  host.value.dataset.tnModelTargetProgress=targetProgress.toFixed(4)
  host.value.dataset.tnModelFrameElapsed=elapsed.toFixed(1)
  if(pointerCapable){
    host.value.dataset.tnPointerEnabled=String(enabled)
    host.value.dataset.tnPointerOffset=pointerCurrent.map(v=>v.toFixed(4)).join(',')
  }
  if(settling)schedule()
  if(lastRendered===current&&lastPointer.every((v,i)=>v===pointerCurrent[i]))return
  lastRendered=current
  lastPointer=[...pointerCurrent]
  let b=shots.findIndex(s=>s.at>=current)
  if(b<1)b=1
  const from=shots[b-1],to=shots[b]
  const t=clamp((current-from.at)/Math.max(.00001,to.at-from.at),0,1)
  const blend=(a,b)=>THREE.MathUtils.lerp(a,b,t*t*(3-2*t))
  const filmPose=fullFilm?filmCameraPose(current,filmDirection):null
  let yaw=THREE.MathUtils.degToRad(blend(from.yaw,to.yaw))
  if(fullFilm) yaw=THREE.MathUtils.degToRad(shots[0].yaw+filmPose.yaw)
  const modelYaw=THREE.MathUtils.degToRad(fullFilm?shots[0].modelYaw+filmTurn*current:blend(from.modelYaw,to.modelYaw))
  const lift=fullFilm||props.ground?0:blend(from.lift,to.lift)
  const lightAngle=(stableCamera?THREE.MathUtils.degToRad(filmPose.light):THREE.MathUtils.degToRad(blend(from.light,to.light)))+THREE.MathUtils.degToRad(pointerCurrent[0]*12)
  const tiltPitch=fullFilm&&filmTurn>0?finite(filmPose.tiltPitch,0):0
  const tiltRoll=fullFilm&&filmTurn>0?finite(filmPose.tiltRoll,0):0
  modelPivot.rotation.set(THREE.MathUtils.degToRad(tiltPitch),modelYaw,THREE.MathUtils.degToRad(tiltRoll),'ZXY')
  modelPivot.position.y=lift
  // The trusted track fits this exact Y-X-Z transform.
  const posedCorners=corners.map(c=>c.clone().applyQuaternion(modelPivot.quaternion).addScaledVector(yAxis,lift))
  const focus=fullFilm&&directorPlan?directorFocus(directorPlan,staticFilm?0:current):null
  const focusPoint=focus?new THREE.Vector3(...focus.point).applyQuaternion(modelPivot.quaternion).addScaledVector(yAxis,lift):null
  if(focus){
    host.value.dataset.tnDirectorFocus=focus.kind
    host.value.dataset.tnDirectorWeight=focus.weight.toFixed(5)
    host.value.dataset.tnDirectorApplied='false'
    // All supported subjects get a bounded light sweep toward the chosen detail;
    // buildings/vehicles retain their existing safe camera tracks.
    keyLight.target.position.copy(focusPoint).multiplyScalar(focus.weight*.65)
    keyLight.target.updateMatrixWorld()
  }
  if(fullFilm)host.value.dataset.tnModelTilt=[tiltPitch,tiltRoll].map(v=>v.toFixed(3)).join(',')
  if(stableCamera&&filmPose&&filmKeyBase>0)keyLight.intensity=filmKeyBase*finite(filmPose.keyGain,1)*(premiumFilm?.86+.28*Math.sin(Math.PI*current):1)
  if(premiumRim){premiumRim.intensity=premiumRimBase*(premiumFilm?1.35+.55*Math.sin(Math.PI*current):1);if(premiumFilm)premiumRim.position.set(-4*Math.cos(lightAngle),2+Math.sin(Math.PI*current)*2,-5);else premiumRim.position.set(-4,2,-5)}
  if(premiumFill)premiumFill.intensity=premiumFillBase*(premiumFilm?.65:1)
  keyLight.position.set(4*Math.cos(lightAngle)+5*Math.sin(lightAngle),6-pointerCurrent[1]*.6,5*Math.cos(lightAngle)-4*Math.sin(lightAngle))
  let pitch=THREE.MathUtils.degToRad(stableCamera?shots[0].pitch+filmPose.pitch:blend(from.pitch,to.pitch))
  // Avoid an end-on opening shot of elongated horizontal objects.
  const size=modelSize
  const opening=1-THREE.MathUtils.smoothstep(current,0,.25)
  if(!fullFilm && motionName==='custom' && size.z>size.x*1.5 && size.z>size.y*1.4 && Math.abs(Math.sin(yaw))<.5){
    yaw+=(Math.sin(yaw)<0?-1:1)*.65*opening
  } else if(!fullFilm && motionName==='custom' && size.x>size.z*1.5 && size.x>size.y*1.4 && Math.abs(Math.cos(yaw))<.5){
    yaw+=.65*opening
  }
  const direction=new THREE.Vector3(Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch),Math.cos(yaw)*Math.cos(pitch))
  const centeredFilm=fullFilm&&filmRoot.hasAttribute('data-tn-film-background')
  const target=centeredFilm?new THREE.Vector3():new THREE.Vector3(...from.target.map((v,i)=>blend(v,to.target[i])*radius*(1-opening)))
  // Shift only the camera composition, never the full viewport canvas.
  const captionShift=fullFilm&&!centeredFilm&&!motionQuery.matches ? .09*(pinnedFrame?.title||0) : 0
  if(fullFilm){
    const w=renderWidth,h=renderHeight
    if(captionShift>0)camera.setViewOffset(w,h,0,-h*captionShift,w,h)
    else if(camera.view?.enabled)camera.clearViewOffset()
  }
  const halfV=THREE.MathUtils.degToRad(camera.fov/2)
  const tanV=Math.tan(halfV),tanH=tanV*camera.aspect
  const right=new THREE.Vector3().crossVectors(new THREE.Vector3(0,1,0),direction).normalize()
  const up=new THREE.Vector3().crossVectors(direction,right).normalize()
  // Solve perspective fit for all eight corners, taking depth into account.
  // A factor of 1 fits the box inside 84% of the limiting screen dimension.
  let distance
  if(stableCamera){
    if(!cameraTrack)cameraTrack=stableFilmCameraTrack(corners.map(c=>c.toArray()),shots[0].yaw,shots[0].pitch,shots[0].modelYaw,filmTurn,camera.aspect,camera.fov,filmDirection)
    distance=filmCameraDistance(cameraTrack,current)*(fullFilm?filmPose.distance:1)
    host.value.dataset.tnModelCameraMode=cameraTrack.mode
    if(cameraTrack.shotCoverage)host.value.dataset.tnModelShotCoverage='1'
    host.value.dataset.tnModelCameraDistance=distance.toFixed(5)
    if(pointerCurrent.some(Boolean)){
      const [dyaw,dpitch]=filmPointerOrbit(posedCorners.map(c=>c.toArray()),yaw,pitch,distance,camera.aspect,camera.fov,...pointerCurrent,filmDirection)
      yaw+=dyaw;pitch+=dpitch
      direction.set(Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch),Math.cos(yaw)*Math.cos(pitch))
    }
  } else {
    let fit=.15
    for(const corner of posedCorners){
      const rel=corner.clone().sub(target)
      const depth=rel.dot(direction)
      fit=Math.max(fit,depth+Math.abs(rel.dot(right))/(tanH*.84),depth+Math.abs(rel.dot(up))/(tanV*(.84-2*captionShift)),depth+.15)
    }
    const zoom=centeredFilm?1:blend(from.distance,to.distance)
    distance=fit*(primaryHero?clamp(zoom,1,1.08):(opening>0?THREE.MathUtils.lerp(zoom,clamp(zoom,.98,1.08),opening):zoom))
  }
  if(camera.zoom!==1){camera.zoom=1;camera.updateProjectionMatrix()}
  const far=Math.max(100,distance+radius*8)
  if(camera.far!==far){camera.far=far;camera.updateProjectionMatrix()}
  camera.position.copy(target).addScaledVector(direction,distance)
  camera.lookAt(target)
  camera.updateMatrixWorld()
  if(centeredFilm){
    // setViewOffset persists between frames. Measure from the base projection,
    // otherwise centering compounds the previous scroll frame's product drift.
    if(camera.view?.enabled)camera.clearViewOffset()
    let initial=posedCorners.map(v=>v.clone().project(camera))
    const w=renderWidth,h=renderHeight
    let xs=initial.map(p=>p.x),ys=initial.map(p=>p.y)
    if((staticFilm&&filmDirection==='compact-product')||(stableCamera&&filmDirection!=='compact-product')){
      const coverage=Math.max(Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys))/2
      camera.zoom=filmDirection==='compact-product'?staticProductZoom(coverage):centeredFilmZoom(coverage)
      camera.updateProjectionMatrix()
      initial=posedCorners.map(v=>v.clone().project(camera))
      xs=initial.map(p=>p.x);ys=initial.map(p=>p.y)
    }
    const product=filmRoot.dataset.tnFilmComposition==='product'&&!motionQuery.matches
    const extentX=(Math.max(...xs)-Math.min(...xs))/2
    const extentY=(Math.max(...ys)-Math.min(...ys))/2
    const requestedShift=product?(filmDirection==='legacy'?Math.sin(current*2*Math.PI)*.065:finite(filmPose.shift,0)):0
    const requestedVerticalShift=product ? .035 : 0
    let shift=product?clampFilmCompositionShift(requestedShift,extentX):0
    let verticalShift=product?clampFilmCompositionShift(requestedVerticalShift,extentY):0
    delete host.value.dataset.tnEditorialScale
    delete host.value.dataset.tnEditorialZone
    delete host.value.dataset.tnPremiumProduct
    delete host.value.dataset.tnPremiumCrop
    delete host.value.dataset.tnPremiumMaxHeight
    if(filmRoot.dataset.tnFilmEditorial==='1'&&!staticFilm){
      const screen=filmScreen.getBoundingClientRect()
      const copy=filmRoot.querySelector('.hero-content')?.getBoundingClientRect()
      const caption=filmRoot.querySelector('.tn-film-captions')?.getBoundingClientRect()
      const split=matchMedia('(min-width:1024px) and (min-aspect-ratio:5/4)').matches
      const top=clamp((header?.getBoundingClientRect().bottom??0)-screen.top,0,h*.22)/h+.025
      const gap=16
      const left=split?clamp((Math.max(copy?.right??screen.left+w*.32,caption?.right??screen.left+w*.32)-screen.left+gap)/w,.32,.72):.04
      const bottom=split?.94:clamp((Math.min(copy?.top??screen.top+h*.65,caption?.top??screen.top+h*.88)-screen.top-gap)/h,top+.035,.88)
      const zone=[left,top,.96,bottom]
      let frame=premiumFilm?premiumProductFrame(extentX,extentY,zone,current):editorialFrame(extentX,extentY,zone,.5+shift,split?.5-verticalShift:(top+bottom)/2,!split)
      if(premiumFilm&&focusPoint&&focus.weight>0&&directorPlan.mode!=='center'){
        const point=focusPoint.clone().project(camera)
        const centerX=(Math.min(...xs)+Math.max(...xs))/2,centerY=(Math.min(...ys)+Math.max(...ys))/2
        if(Number.isFinite(point.z)&&Math.abs(point.z)<=1){
          frame=directorReframe(frame,extentX,extentY,[(point.x-centerX)*frame.scale/2,(centerY-point.y)*frame.scale/2],zone,focus.weight)
          host.value.dataset.tnDirectorApplied=String(frame.applied)
        }
      }
      if(premiumFilm){host.value.dataset.tnPremiumProduct='1';host.value.dataset.tnPremiumCrop=String(frame.crop);host.value.dataset.tnPremiumMaxHeight=frame.maxHeight.toFixed(5)}
      camera.zoom=frame.scale
      camera.updateProjectionMatrix()
      initial=posedCorners.map(v=>v.clone().project(camera))
      xs=initial.map(p=>p.x);ys=initial.map(p=>p.y)
      // CSS screen Y is downward; the projection's vertical shift is upward.
      const [editorialX,editorialY]=editorialProjectionShift(frame)
      shift=editorialX;verticalShift=editorialY
      host.value.dataset.tnEditorialScale=frame.scale.toFixed(5)
      host.value.dataset.tnEditorialZone=zone.map(v=>v.toFixed(5)).join(',')
    }
    const [x,y]=centeredViewOffset(xs,ys,w,h)
    host.value.dataset.tnModelCompositionShift=[shift,verticalShift].map(v=>v.toFixed(4)).join(',')
    camera.setViewOffset(w,h,x-shift*w,y+verticalShift*h,w,h)
  }
  if(stableCamera&&groundPlane)groundPlane.rotation.z=modelYaw
  if(props.ground&&!stableCamera)renderer.shadowMap.needsUpdate=true
  if(focusPoint){
    const p=focusPoint.clone().project(camera)
    host.value.dataset.tnDirectorScreen=[(p.x+1)/2,(1-p.y)/2,p.z].map(v=>v.toFixed(5)).join(',')
  }
  renderer.render(scene,camera)
  const projected=posedCorners.map(v=>v.clone().project(camera))
  const xs=projected.map(v=>v.x),ys=projected.map(v=>v.y)
  const extentX=(Math.max(...xs)-Math.min(...xs))/2
  const extentY=(Math.max(...ys)-Math.min(...ys))/2
  // Projected AABB is a conservative diagnostic, not a pixel/silhouette mask.
  host.value.dataset.tnModelScreenBounds=[(Math.min(...xs)+1)/2,(1-Math.max(...ys))/2,(Math.max(...xs)+1)/2,(1-Math.min(...ys))/2].map(v=>v.toFixed(4)).join(',')
  host.value.dataset.tnModelCoverage=Math.max(extentX,extentY).toFixed(4)
  host.value.dataset.tnModelWidth=extentX.toFixed(4)
  host.value.dataset.tnModelHeight=extentY.toFixed(4)
  host.value.dataset.tnModelDepthClipped=String(projected.some(v=>!Number.isFinite(v.z)||Math.abs(v.z)>1))
  host.value.dataset.tnModelClipped=String(projected.some(v=>Math.abs(v.x)>1.02||Math.abs(v.y)>1.02||Math.abs(v.z)>1))
  host.value.dataset.tnCameraProgress=current.toFixed(4)
  host.value.dataset.tnCameraYaw=yaw.toFixed(4)
  host.value.dataset.tnCameraPose=[...camera.position.toArray(),...target.toArray()].map(x=>x.toFixed(4)).join(',')
  host.value.dataset.tnModelMotionPose=[...camera.position.toArray(),...target.toArray(),modelYaw,lift,...keyLight.position.toArray()].map(x=>x.toFixed(4)).join(',')
  host.value.dataset.tnObjectYaw=modelYaw.toFixed(4)
  host.value.dataset.tnRelativeYaw=THREE.MathUtils.radToDeg(yaw-modelYaw).toFixed(2)
  host.value.dataset.tnFrames=String(++frameCount)
  if(assetPreviewYaw!==null)host.value.dataset.tnAssetPreviewYaw=String(assetPreviewYaw)
}
onMounted(async()=>{
  try{
    if(!/^tn-models\/[A-Za-z0-9_-]+\/model\.gltf$/.test(props.modelPath)) throw new Error('Invalid local path')
    motionQuery=matchMedia('(prefers-reduced-motion: reduce)')
    primaryHero=role==='primary'&&Boolean(host.value.closest('[data-tn-section="home"]'))
    shots=normalizedShots()
    filmRoot=primaryHero?host.value.closest('[data-tn-hero-film]'):null
    chapter=filmRoot||host.value.closest('[data-tn-camera-track]')||host.value
    header=document.querySelector('[data-tn-header]')
    if(filmRoot){
      filmScreen=filmRoot.querySelector('.tn-film-screen')
      if(filmRoot.dataset.tnFilmExperience==='1'&&/^#[0-9a-f]{6}$/i.test(props.accent))filmStyle('--tn-exp-accent',props.accent)
      filmActions=filmRoot.querySelector('.hero-actions')
      filmCaptions=Array.from(filmRoot.querySelectorAll('[data-tn-film-caption]'))
      smoothFilm=Boolean(filmScreen&&filmRoot.dataset.tnFilmEngine==='smooth')
      stableCamera=smoothFilm&&filmRoot.hasAttribute('data-tn-film-background')&&filmRoot.dataset.tnFilmCamera==='stable'
      filmTurn=clamp(Number(filmRoot.dataset.tnFilmTurn??180),0,360)
      const start=shots[0]
      shots=presetShots('hero_turn',finite(start?.yaw,props.openingYaw),1).map(s=>({...s,modelYaw:s.modelYaw+finite(start?.modelYaw,0)}))
    } else if(primaryHero) shots=heroMotionShots(shots,props.openingYaw)
    loadStage='webgl-renderer'
    renderer=new THREE.WebGLRenderer({antialias:true,alpha:true,powerPreference:'high-performance'})
    renderer.outputColorSpace=THREE.SRGBColorSpace
    renderer.toneMapping=THREE.ACESFilmicToneMapping
    renderer.toneMappingExposure=clamp(finite(props.exposure,1.1),.5,2)
    renderer.setClearColor(0x000000,0)
    renderer.shadowMap.enabled=props.ground&&!stableCamera
    renderer.shadowMap.type=THREE.PCFSoftShadowMap
    renderer.shadowMap.autoUpdate=false
    renderer.domElement.style.cssText=filmRoot?.hasAttribute('data-tn-film-background')?'position:absolute;inset:0;display:block;width:100%;height:100%;margin:0;padding:0;pointer-events:none;transform:none;':'display:block;width:100%;height:100%;pointer-events:none;'
    renderer.domElement.setAttribute('aria-hidden','true')
    renderer.domElement.addEventListener('webglcontextlost',lost)
    host.value.append(renderer.domElement)
    scene=new THREE.Scene()
    camera=new THREE.PerspectiveCamera(38,1,.01,100)
    loadStage='studio-environment'
    pmrem=new THREE.PMREMGenerator(renderer)
    const room=new RoomEnvironment()
    try { env=pmrem.fromScene(room,.04); scene.environment=env.texture }
    finally { room.dispose() }
    scene.environmentIntensity=lighting.environment
    const filmLighting=filmRoot?.dataset.tnFilmLighting
    const keyWeight=filmLighting==='softbox'?.85:1
    const fillWeight=filmLighting==='dramatic'?.72:1
    const rimWeight=filmLighting==='dramatic'?1.18:1
    const key=new THREE.DirectionalLight(0xfff4e6,lighting.key*keyWeight)
    keyLight=key
    filmKeyBase=key.intensity
    key.position.set(4,6,5); scene.add(key);scene.add(key.target)
    if(props.ground&&!stableCamera){
      key.castShadow=true
      const shadowSize=innerWidth<=760?512:1024
      key.shadow.mapSize.set(shadowSize,shadowSize)
      Object.assign(key.shadow.camera,{left:-2.4,right:2.4,top:2.4,bottom:-2.4,near:.1,far:20})
      key.shadow.camera.updateProjectionMatrix()
      key.shadow.normalBias=.025
    }
    const rim=new THREE.DirectionalLight(props.accent,lighting.rim*rimWeight)
    rim.position.set(-4,2,-5); scene.add(rim)
    premiumRim=rim;premiumRimBase=rim.intensity
    const fill=new THREE.HemisphereLight(0xc3d8ff,0x28221d,lighting.fill*fillWeight)
    scene.add(fill)
    premiumFill=fill;premiumFillBase=fill.intensity
    resize()
    loadStage='gltf-load'
    const loader=new GLTFLoader()
    const gltf=await loader.loadAsync(import.meta.env.BASE_URL+props.modelPath)
    if(disposed || !renderer){disposeModel(gltf.scene);return}
    loadStage='model-bounds'
    model=gltf.scene
    const box=new THREE.Box3().setFromObject(model)
    if(box.isEmpty())throw new Error('Empty model')
    const sphere=box.getBoundingSphere(new THREE.Sphere())
    if(!Number.isFinite(sphere.radius)||sphere.radius<=0)throw new Error('Invalid model bounds')
    // Normalize without changing the source geometry or materials.
    const pivot=new THREE.Group()
    modelPivot=pivot
    model.position.sub(sphere.center)
    pivot.add(model); pivot.scale.setScalar(1/sphere.radius); scene.add(pivot)
    radius=1
    scene.updateMatrixWorld(true)
    bounds=new THREE.Box3().setFromObject(pivot)
    modelSize=bounds.getSize(new THREE.Vector3())
    if(filmRoot?.dataset.tnFilmDirection){
      filmDirection=resolvedFilmDirection(filmRoot.dataset.tnFilmDirection,modelSize.toArray())
      if(filmDirection==='universal')filmTurn=0
      host.value.dataset.tnFilmDirection=filmDirection
      if(filmDirection==='compact-product'&&modelSize.y>Math.max(modelSize.x,modelSize.z)*1.15)filmData('tnProductPortrait','1')
      host.value.dataset.tnDirectorRuntime='1'
      host.value.dataset.tnFilmEffectiveTurn=String(filmTurn)
    }
    if(primaryHero&&filmRoot?.dataset.tnFilmDirector==='3'){
      // Use normalized mesh-local boxes, not texture pixels or remote inference.
      // Ignore animated/skinned and instanced geometry; whole-object fallback is safe.
      const parts=[]
      try{
        model.traverse(o=>{
          if(parts.length>=256||!o.isMesh||o.isSkinnedMesh||o.isInstancedMesh||!o.geometry||!o.visible)return
          if(!o.geometry.boundingBox)o.geometry.computeBoundingBox()
          if(!o.geometry.boundingBox||o.geometry.boundingBox.isEmpty())return
          const box=o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld)
          const materials=Array.isArray(o.material)?o.material.slice(0,4):[o.material]
          const parent=o.parent===model?'':o.parent?.name||''
          parts.push({name:[o.name,parent,...materials.map(m=>m?.name||'')].join(' ').slice(0,300),min:box.min.toArray(),max:box.max.toArray()})
        })
        directorPlan=directorPoints(parts,bounds.min.toArray(),bounds.max.toArray(),filmDirection,props.label)
      }catch{directorPlan=directorPoints([],bounds.min.toArray(),bounds.max.toArray(),filmDirection,props.label)}
      host.value.dataset.tnDirectorVersion='3'
      host.value.dataset.tnDirectorMode=directorPlan.mode
      host.value.dataset.tnDirectorFamily=directorPlan.family
      host.value.dataset.tnDirectorPrimary=directorPlan.primary.kind
      host.value.dataset.tnDirectorSecondary=directorPlan.secondary.kind
      host.value.dataset.tnDirectorParts=String(parts.length)
    }
    corners=[]
    for(const x of [bounds.min.x,bounds.max.x])
      for(const y of [bounds.min.y,bounds.max.y])
        for(const z of [bounds.min.z,bounds.max.z]) corners.push(new THREE.Vector3(x,y,z))
    if(props.ground){
      if(stableCamera){
        // A cheap soft contact shadow avoids re-rendering every model triangle
        // into a shadow map on every scroll frame. The imported asset is unchanged.
        const side=64,data=new Uint8Array(side*side*4)
        for(let y=0;y<side;y++)for(let x=0;x<side;x++){
          const r=Math.hypot((x+.5)/side*2-1,(y+.5)/side*2-1)
          data[(y*side+x)*4+3]=Math.round(255*Math.pow(Math.max(0,1-r*r),2))
        }
        contactTexture=new THREE.DataTexture(data,side,side,THREE.RGBAFormat)
        contactTexture.minFilter=contactTexture.magFilter=THREE.LinearFilter
        contactTexture.needsUpdate=true
        groundPlane=new THREE.Mesh(new THREE.PlaneGeometry(Math.max(.15,modelSize.x*1.45),Math.max(.15,modelSize.z*1.45)),new THREE.MeshBasicMaterial({map:contactTexture,transparent:true,opacity:.45,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1}))
      } else {
        model.traverse(o=>{if(o.isMesh){o.castShadow=true;o.receiveShadow=true}})
        groundPlane=new THREE.Mesh(new THREE.PlaneGeometry(8,8),new THREE.ShadowMaterial({opacity:.35}))
        groundPlane.receiveShadow=true
      }
      groundPlane.rotation.x=-Math.PI/2
      groundPlane.position.y=bounds.min.y-.012
      scene.add(groundPlane)
    }
    loadStage='ready'
    state.value='ready'
    observer=new ResizeObserver(resize); observer.observe(host.value)
    intersection=new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;schedule()},{rootMargin:'120px'})
    intersection.observe(host.value)
    window.addEventListener('scroll',schedule,{passive:true})
    window.addEventListener('resize',resize,{passive:true})
    motionQuery.addEventListener('change',schedule)
    pointerCapable=Boolean(stableCamera&&filmScreen&&filmRoot?.dataset.tnFilmVersion==='2')
    if(pointerCapable){
      host.value.dataset.tnPointerRuntime='1'
      pointerQuery=matchMedia('(hover: hover) and (pointer: fine)')
      pointerQuery.addEventListener('change',pointerPreferenceChanged)
      motionQuery.addEventListener('change',pointerPreferenceChanged)
      window.addEventListener('pointermove',movePointer,{passive:true,capture:true})
      window.addEventListener('pointerout',leavePointer,{passive:true})
      window.addEventListener('blur',resetPointer)
      document.addEventListener('visibilitychange',pointerPreferenceChanged)
    }
    schedule()
  } catch { if(!disposed)fail() }
})
onBeforeUnmount(()=>{disposed=true;cleanup()})
</script>
<template>
  <div ref="host" class="tn-cinema-model" :class="{ 'tn-cinema-accent': role==='accent' }" :data-tn-model="modelPath" :data-tn-model-role="role" :data-tn-motion-preset="motionName" :data-tn-lighting="lightingName" :data-tn-model-state="state" role="img" :aria-label="label">
    <div v-if="state !== 'ready'" class="tn-cinema-fallback">
      <slot name="fallback"><span>{{ label }}</span></slot>
    </div>
  </div>
</template>
<style scoped>
.tn-cinema-model{position:relative;display:block;width:100%;height:100%;min-height:240px;overflow:hidden;isolation:isolate}
.tn-cinema-model.tn-cinema-accent{min-height:100px}
.tn-cinema-fallback{position:absolute;inset:0;display:grid;place-items:center;text-align:center}
.tn-cinema-fallback :deep(img){width:100%;height:100%;object-fit:cover}
</style>

<style>
/* Only model pages: one native vertical scroll controller. Local carousels retain snap. */
html:has([data-tn-model]),body:has([data-tn-model]){scroll-behavior:auto!important;scroll-snap-type:none!important}
</style>
