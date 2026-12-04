// Trusted, deterministic scroll motion. No dependencies, timers or network.
export const MOTION_PRESETS = Object.freeze([
  'custom','orbit_soft','orbit_dramatic','turntable','front_reveal',
  'fly_by','detail_focus','parallax_massive','idle_float','edge_spin_soft','light_sweep','hero_turn'
])
export const LIGHTING_PRESETS = Object.freeze({
  studio: Object.freeze({key:3,rim:2.8,fill:1,environment:1}),
  softbox: Object.freeze({key:2.4,rim:1.5,fill:1.4,environment:1.15}),
  dramatic: Object.freeze({key:3.6,rim:3.4,fill:.55,environment:.75}),
  editorial: Object.freeze({key:2.8,rim:1.8,fill:1.2,environment:1.1}),
  silhouette: Object.freeze({key:1.4,rim:4,fill:.8,environment:.85})
})
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v))
const finite=(v,f)=>typeof v==='number'&&Number.isFinite(v)?v:f

// All offsets are relative to the inspected opening angle. No random per-frame motion.
export function presetShots(name, openingYaw=50, strength=1) {
  const yaw=clamp(finite(openingYaw,50),-360,360)
  const k=clamp(finite(strength,1),.25,1.25)
  const shot=(at,dy=0,pitch=14,distance=1,target=[0,0,0],modelYaw=0,lift=0,light=0)=>({
    at,yaw:yaw+dy*k,pitch:14+(pitch-14)*k,distance:1+(distance-1)*k,
    target:target.map(v=>v*k),modelYaw:modelYaw*k,lift:lift*k,light:light*k
  })
  switch(name){
    case 'hero_turn': return [shot(0),shot(.25,-8,12,1.04,[0,0,0],14,0,18),shot(.65,-22,10,1,[.035,0,0],42,0,48),shot(1,-32,15,1.04,[0,0,0],58,0,75)]
    case 'orbit_soft': return [shot(0),shot(.5,-35,17,.98),shot(1,-75,12,1.05)]
    case 'orbit_dramatic': return [shot(0),shot(.38,-50,8,1.08),shot(.72,-100,20,.98),shot(1,-155,14,1.05)]
    case 'turntable': return [shot(0),shot(.5,0,14,1,[0,0,0],90),shot(1,0,14,1,[0,0,0],180)]
    case 'front_reveal': return [shot(0),shot(.4,-18,10,1.05),shot(1,-62,12,1)]
    case 'fly_by': return [shot(0),shot(.42,22,9,1.08,[-.12,0,0]),shot(1,-36,17,1.12,[.12,0,0])]
    case 'detail_focus': return [shot(0,0,14,1.12),shot(.55,-25,18,.98,[0,.05,0]),shot(1,-48,12,1.1)]
    case 'parallax_massive': return [shot(0),shot(.5,-14,11,1.02,[-.06,0,0]),shot(1,-28,16,1.08,[.06,0,0])]
    case 'idle_float': return [shot(0),shot(.33,5,14,1,[0,0,0],12,.06),shot(.66,-5,14,1,[0,0,0],-8,.025),shot(1,0,14,1)]
    case 'edge_spin_soft': return [shot(0),shot(.5,0,16,1,[0,0,0],28),shot(1,0,12,1,[0,0,0],-18)]
    case 'light_sweep': return [shot(0),shot(.5,0,14,1,[0,0,0],0,0,65),shot(1,0,14,1,[0,0,0],0,0,-45)]
    default: return []
  }
}

/** A primary hero needs a visible change of relative view, not merely moving lights. */
export function heroMotionShots(shots,openingYaw=50) {
  const relative=s=>finite(s.yaw,openingYaw)-finite(s.modelYaw,0)
  const angles=shots.map(relative)
  if(angles.length>=2&&Math.max(...angles)-Math.min(...angles)>=60) return shots
  const start=shots[0]
  return presetShots('hero_turn',finite(start?.yaw,openingYaw),1).map(s=>({...s,modelYaw:s.modelYaw+finite(start?.modelYaw,0)}))
}
export function cameraTrackProgress(top,height,viewport,sticky=false,inset=0) {
  const travel=sticky&&height>=viewport*1.35
    ?Math.max(viewport*.35,height-(viewport-inset))
    :Math.max(viewport*.35,height*.48)
  return clamp((inset-top)/travel,0,1)
}

// One native-scroll track, reversible; reveal begins after the opening act.
export function heroFilmProgress(top,height,viewport) {
  const progress=clamp(-top/Math.max(1,height-viewport),0,1)
  const x=clamp((progress-.38)/.18,0,1)
  return {progress,motion:clamp(progress/.86,0,1),reveal:x*x*(3-2*x)}
}

export function pinnedFilmFrame(top,height,viewport,turn=360,compact=false) {
  const travel=Math.max(0,height-viewport)
  const offset=clamp(-top,0,travel)
  const progress=travel>0?offset/travel:0
  const motion=progress
  const fade=(a,b)=>{const x=clamp((progress-a)/(b-a),0,1);return x*x*(3-2*x)}
  return {offset,progress,motion,angle:clamp(finite(turn,360),0,360)*motion,title:compact?fade(.10,.18):fade(.16,.25),description:compact?fade(.28,.38):fade(.40,.50),actions:compact?fade(.48,.58):fade(.65,.75)}
}

const filmProfiles={
  'large-static':[1.7,.7,35,0],
  'large-dynamic':[1.3,1,65,0],
  'compact-product':[1,1,55,.065],
  organic:[.8,1.3,25,0],
  abstract:[1.2,1.6,75,0],
  'human-scale':[1.5,.8,40,0],
  universal:[.8,.7,25,0],
  legacy:[1,1,55,0],
}

export function resolvedFilmDirection(direction, dimensions) {
  if(!direction)return 'legacy'
  const valid=dimensions.length===3&&dimensions.every(value=>Number.isFinite(value)&&value>0)
  if(!valid||Math.max(...dimensions)/Math.min(...dimensions)>30)return 'universal'
  return Object.hasOwn(filmProfiles,direction)?direction:'universal'
}

// Five authored shots: opening, reveal, detail, character, finale.
// Columns: relative camera yaw, pitch offset, dolly, light azimuth, screen drift, key intensity.
// Keep camera motion conservative: stableFilmCameraTrack fits every pose before rendering.
const directorShots = Object.freeze({
  'large-static': [[0,0,1.10,-14,0,.92],[-18,3,1.08,10,0,1.05],[-32,6,1.03,30,0,1.12],[-46,2,1.08,-18,0,1.04],[-56,0,1.10,0,0,1]],
  'large-dynamic': [[0,0,1.10,-28,0,.88],[-16,-3,1.07,15,0,1.04],[-25,3,1.01,42,0,1.12],[-36,-2,1.06,-30,0,1.05],[-46,0,1.10,4,0,1]],
  'compact-product': [[0,0,1.10,-25,0,.86],[-14,-3,1.06,24,.065,1.03],[9,4,0.94,48,0,1.12],[18,-2,1.06,-35,-.065,1.04],[0,0,1.10,0,0,1]],
  organic: [[0,0,1.10,-12,0,.95],[-10,2,1.08,15,0,1.02],[-16,4,1.05,28,0,1.08],[-8,1,1.08,-15,0,1.02],[0,0,1.10,0,0,1]],
  abstract: [[0,0,1.10,-40,0,.84],[-12,2,1.08,40,0,1.08],[10,3,1.05,65,0,1.15],[18,-2,1.08,-45,0,1.03],[0,0,1.10,0,0,1]],
  'human-scale': [[0,0,1.10,-14,0,.94],[-12,-1,1.08,18,0,1.03],[-18,2,1.05,32,0,1.09],[-25,0,1.08,-18,0,1.02],[-30,0,1.10,0,0,1]],
  universal: [[0,0,1.10,-22,0,.90],[-5,1,1.08,18,0,1.02],[-9,2,1.06,36,0,1.08],[-13,0,1.08,-20,0,1.02],[-16,0,1.10,0,0,1]]
})
// Object choreography is separate from the camera. Angles in degrees.
// Rotate local Y first, then world X and Z; the fit uses the identical transform.
const directorTilts=Object.freeze({
  'large-static':[[0,0],[0,0],[0,0],[0,0],[0,0]],
  'large-dynamic':[[0,0],[0,0],[0,0],[0,0],[0,0]],
  'compact-product':[[0,0],[-5,9],[7,-5],[-4,-11],[0,0]],
  organic:[[0,0],[0,2],[2,0],[0,-2],[0,0]],
  abstract:[[0,0],[6,10],[-8,-5],[4,-9],[0,0]],
  'human-scale':[[0,0],[0,0],[0,0],[0,0],[0,0]],
  universal:[[0,0],[0,0],[0,0],[0,0],[0,0]]
})
export function filmObjectPoint([x,y,z],yaw,pose={}){
  const r=Math.PI/180,a=yaw*r,b=finite(pose.tiltPitch,0)*r,c=finite(pose.tiltRoll,0)*r
  const ca=Math.cos(a),sa=Math.sin(a),cb=Math.cos(b),sb=Math.sin(b),cc=Math.cos(c),sc=Math.sin(c)
  const rx=x*ca+z*sa,rz=z*ca-x*sa
  const py=y*cb-rz*sb,pz=y*sb+rz*cb
  return [rx*cc-py*sc,rx*sc+py*cc,pz]
}
function directedPose(p, direction) {
  const frames=Object.hasOwn(directorShots,direction)?directorShots[direction]:null
  if(!frames)return null
  const i=Math.min(3,Math.floor(p*4))
  const t=p*4-i, e=t*t*(3-2*t)
  const [yaw,pitch,distance,light,shift,keyGain]=frames[i].map((v,j)=>v+(frames[i+1][j]-v)*e)
  const tiltFrames=directorTilts[direction]
  const [tiltPitch,tiltRoll]=tiltFrames[i].map((v,j)=>v+(tiltFrames[i+1][j]-v)*e)
  return {yaw,pitch,distance,light,shift,keyGain,tiltPitch,tiltRoll}

}

/** Evaluate camera, key light and screen composition from the same progress. */
export function filmCameraPose(progress,direction='legacy') {
  const p=clamp(finite(progress,0),0,1)
  const directed=directedPose(p,direction)
  if(directed)return directed
  const shots=[
    {at:0,yaw:0,pitch:0,distance:1.10,light:-12},
    {at:.25,yaw:-7,pitch:-1.5,distance:1.08,light:18},
    {at:.5,yaw:6,pitch:1.5,distance:1.06,light:28},
    {at:.75,yaw:4,pitch:-1,distance:1.08,light:-20},
    {at:1,yaw:0,pitch:0,distance:1.10,light:0}
  ]
  let i=shots.findIndex(s=>s.at>=p)
  if(i<1)i=1
  const a=shots[i-1],b=shots[i]
  const t=clamp((p-a.at)/(b.at-a.at),0,1)
  const eased=t*t*(3-2*t)
  const lerp=(x,y)=>x+(y-x)*eased
  const [orbit,tilt,light,shift]=filmProfiles[direction]||filmProfiles.legacy
  return {yaw:lerp(a.yaw,b.yaw)*orbit,pitch:lerp(a.pitch,b.pitch)*tilt,distance:lerp(a.distance,b.distance),
    light:lerp(a.light,b.light)*light/55,...(direction==='legacy'?{}:{shift:Math.sin(p*2*Math.PI)*shift})}
}

/** One caption occupies a deliberate interval; reverse scrolling reverses both fades. */
export function filmCaptionOpacity(progress,start,end,fade=.025) {
  const p=clamp(finite(progress,0),0,1)
  const a=clamp(finite(start,0),0,1),b=clamp(finite(end,1),0,1)
  if(b<=a)return 0
  const smooth=x=>{const t=clamp(x,0,1);return t*t*(3-2*t)}
  const enter=a===0?1:smooth((p-a)/Math.max(.001,fade))
  const leave=b===1?1:1-smooth((p-(b-fade))/Math.max(.001,fade))
  return Math.min(enter,leave)
}

/** Center the projected bounding box in both axes; units are viewport pixels. */
export function centeredViewOffset(xs,ys,width,height) {
  if(xs.length===0||ys.length===0||!xs.every(Number.isFinite)||!ys.every(Number.isFinite))return [0,0]
  return [(Math.min(...xs)+Math.max(...xs))*width/4,-(Math.min(...ys)+Math.max(...ys))*height/4]
}

/** Keep editorial product drift inside a safe normalized-device-coordinate margin. */
export function clampFilmCompositionShift(shift,halfExtent,safeEdge=1) {
  const edge=clamp(finite(safeEdge,1),.5,1)
  const extent=Math.max(0,finite(halfExtent,edge))
  const limit=Math.max(0,(edge-extent)/2)
  return clamp(finite(shift,0),-limit,limit)
}

/** Fit fractional projected extents to the text-safe area without cropping. */
export function editorialFrame(extentX,extentY,zone,preferredX=.5,preferredY=.5,stacked=false){
  const [l,t,r,b]=zone
  const w=Math.max(.001,r-l),h=Math.max(.001,b-t)
  const scale=Math.min(1,w/Math.max(.001,extentX),h/Math.max(.001,extentY),stacked?h/.86:1)
  const x=clamp(preferredX,l+extentX*scale/2,r-extentX*scale/2)
  const y=clamp(preferredY,t+extentY*scale/2,b-extentY*scale/2)
  return {scale,x,y}
}

// Director v3. A named part is a metadata hint, never a visual recognition claim.
const detailRules=Object.freeze({
  watch:[['dial',/(?<![\p{L}\p{N}])(dial|watch face|watchface|clock face|циферблат)(?![\p{L}\p{N}])/iu],['crown',/(?<![\p{L}\p{N}])(crown|winder|bezel|заводная)(?![\p{L}\p{N}])/iu],['bracelet',/(?<![\p{L}\p{N}])(bracelet|strap|band|ремешок)(?![\p{L}\p{N}])/iu]],
  bottle:[['label',/(?<![\p{L}\p{N}])(label|etikett|этикетка)(?![\p{L}\p{N}])/iu],['cap',/(?<![\p{L}\p{N}])(cap|lid|stopper|nozzle|pump|крышка)(?![\p{L}\p{N}])/iu],['vessel',/(?<![\p{L}\p{N}])(bottle|glass|flacon|флакон)(?![\p{L}\p{N}])/iu]],
  device:[['display',/(?<![\p{L}\p{N}])(display|screen|panel|экран)(?![\p{L}\p{N}])/iu],['lens',/(?<![\p{L}\p{N}])(lens|camera|objective|объектив)(?![\p{L}\p{N}])/iu],['controls',/(?<![\p{L}\p{N}])(button|switch|port|controls)(?![\p{L}\p{N}])/iu]],
  vehicle:[['headlight',/(?<![\p{L}\p{N}])(headlight[s]?|headlamp[s]?|front light[s]?|фара)(?![\p{L}\p{N}])/iu],['wheel',/(?<![\p{L}\p{N}])(wheel[s]?|rim[s]?|tire[s]?|tyre[s]?|колесо)(?![\p{L}\p{N}])/iu],['grille',/(?<![\p{L}\p{N}])(grille|grill|hood|bonnet)(?![\p{L}\p{N}])/iu]],
  architecture:[['entrance',/(?<![\p{L}\p{N}])(entrance|door|portal|entry|вход)(?![\p{L}\p{N}])/iu],['facade',/(?<![\p{L}\p{N}])(facade|façade|window[s]?|фасад)(?![\p{L}\p{N}])/iu],['detail',/(?<![\p{L}\p{N}])(column|stair|balcony|roof)(?![\p{L}\p{N}])/iu]],
  general:[['detail',/(?<![\p{L}\p{N}])(detail|inlay|engraving|emblem|logo|ornament|handle|knob)(?![\p{L}\p{N}])/iu]]
})
function detailFamily(direction,label){
  const s=String(label||'').slice(0,240).toLowerCase()
  if(direction==='large-dynamic')return 'vehicle'
  if(direction==='large-static')return 'architecture'
  if(direction!=='compact-product')return 'general'
  if(/watch|chronograph|clock|час[ыов]|хронограф/.test(s))return 'watch'
  if(/bottle|perfume|flacon|cosmetic|jar|tube|флакон|духи|косметик/.test(s))return 'bottle'
  if(/phone|device|camera|electronic|laptop|smartphone|смартфон|камер|электроник/.test(s))return 'device'
  return 'general'
}
const vector3=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite)
export function directorPoints(parts,modelMin,modelMax,direction,label=''){
  const fallback={version:3,family:detailFamily(direction,label),mode:'center',primary:{kind:'center',point:[0,0,0]},secondary:{kind:'center',point:[0,0,0]}}
  if(!vector3(modelMin)||!vector3(modelMax)||modelMin.some((v,i)=>v>modelMax[i]))return fallback
  const size=Math.hypot(...modelMax.map((v,i)=>v-modelMin[i]))
  if(size<=1e-6)return fallback
  const center=modelMin.map((v,i)=>(v+modelMax[i])/2)
  fallback.primary.point=center;fallback.secondary.point=[...center]
  const rules=detailRules[fallback.family]
  const candidates=[]
  for(const [index,part] of (Array.isArray(parts)?parts.slice(0,256):[]).entries()){
    const {min,max}=part||{}
    if(!vector3(min)||!vector3(max)||min.some((v,i)=>v>max[i]||v<modelMin[i]-.0001||max[i]>modelMax[i]+.0001))continue
    const ratio=Math.hypot(...max.map((v,i)=>v-min[i]))/size
    if(ratio<.025||ratio>.88)continue
    const point=min.map((v,i)=>(v+max[i])/2)
    const raw=String(part.name||'').slice(0,300).replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[_./-]/g,' ')
    const role=rules.findIndex(([,pattern])=>pattern.test(raw))
    // Favor a useful sized part instead of tiny hardware or an entire assembly.
    const sizeScore=1-Math.abs(ratio-.32),centrality=1-Math.hypot(...point.map((v,i)=>v-center[i]))/size
    candidates.push({index,role,kind:role>=0?rules[role][0]:'geometry',point,score:2*sizeScore+centrality})
  }
  const semantic=candidates.filter(c=>c.role>=0).sort((a,b)=>a.role-b.role||b.score-a.score||a.index-b.index)
  const geometry=[...candidates].sort((a,b)=>b.score-a.score||a.index-b.index)
  const primary=semantic[0]||geometry[0]
  if(!primary)return fallback
  const secondary=semantic.find(c=>c.kind!==primary.kind&&Math.hypot(...c.point.map((v,i)=>v-primary.point[i]))>size*.035)||geometry.find(c=>Math.hypot(...c.point.map((v,i)=>v-primary.point[i]))>size*.12)||primary
  const clean=c=>({kind:c.kind,point:c.point})
  return {...fallback,mode:semantic.length?'metadata':'geometry',primary:clean(primary),secondary:clean(secondary)}
}
// A single reversible timeline. No per-frame inference or extra render loop.
export function directorFocus(plan,progress){
  const p=clamp(finite(progress,0),0,1),smooth=t=>t*t*(3-2*t)
  const weight=p<=.5?smooth(p*2):smooth((1-p)*2)
  const mix=smooth(clamp((p-.5)/.25,0,1))
  const a=plan.primary,b=plan.secondary
  return {point:a.point.map((v,i)=>v+(b.point[i]-v)*mix),weight,kind:mix<.5?a.kind:b.kind}
}
/** Reframe the point of interest, preserving the approved crop envelope.
 * relative is the projected point relative to the AABB center, in CSS fractions.
 */
export function directorReframe(frame,extentX,extentY,relative,zone,weight){
  const [l,t,r,b]=zone
  if(!Array.isArray(relative)||relative.length!==2||!relative.every(Number.isFinite)||weight<=0)return {...frame,applied:false}
  const ex=extentX*frame.scale,ey=extentY*frame.scale
  const minX=l+ex/2,maxX=r-ex/2
  // Keep the entire object in safe bounds unless an intentional crop is already allowed.
  const minY=(frame.crop?-.30:t)+ey/2,maxY=(frame.crop?1.30:b)-ey/2
  if(minX>maxX+1e-8||minY>maxY+1e-8)return {...frame,applied:false}
  const x=clamp(frame.x+((l+r)/2-frame.x-relative[0])*weight,minX,Math.max(minX,maxX))
  const y=clamp(frame.y+(.50-frame.y-relative[1])*weight,minY,Math.max(minY,maxY))
  const px=x+relative[0],py=y+relative[1]
  if(px<l||px>r||py<Math.max(t,.04)||py>Math.min(b,.96))return {...frame,applied:false}
  return {...frame,x,y,applied:true}
}

/** Desktop product film: optical enlargement with a bounded vertical crop.
 * Horizontal text protection is unconditional. Broad objects fall back to
 * a full-object shot when a macro would enter the copy column.
 */
export function premiumProductFrame(extentX,extentY,zone,progress){
  const p=clamp(finite(progress,0),0,1)
  const [l,t,r,b]=zone,w=r-l,h=b-t
  const i=Math.min(3,Math.floor(p*4)),f=p*4-i,e=f*f*(3-2*f)
  const targets=[.78,1.13,1.55,1.18,.78]
  const weights=[0,.65,1,.65,0]
  const target=targets[i]+(targets[i+1]-targets[i])*e
  const weight=weights[i]+(weights[i+1]-weights[i])*e
  // At both endpoints respect the entire safe zone. Interior shots can
  // extend vertically, never more than 30% beyond either viewport edge.
  const allowedHeight=h+(1.55-h)*weight
  const scale=Math.min(2.5,w/Math.max(.001,extentX),allowedHeight/Math.max(.001,extentY),target/Math.max(.001,Math.max(extentX,extentY)))
  const ex=extentX*scale,ey=extentY*scale
  const x=clamp(.72,l+ex/2,r-ex/2)
  const crop=weight>0&&ey>h+.00001
  const y=crop?(t+b)/2:clamp(.52,t+ey/2,b-ey/2)
  return {scale,x,y,crop,weight,target,maxHeight:w*extentY/Math.max(.001,extentX)}
}

/** Convert a screen-space center (Y increases downward) into the shift
 * convention used by PerspectiveCamera.setViewOffset below: positive
 * vertical offset moves the projected object UP. Keep legacy drift intact.
 */
export function editorialProjectionShift(frame){
  return [frame.x-.5,.5-frame.y]
}

/** Frame-rate independent, bounded scroll easing. Exact endpoints after settling. */
export function smoothScrollProgress(current,target,elapsedMs) {
  const end=clamp(finite(target,0),0,1)
  const start=clamp(finite(current,end),0,1)
  if(Math.abs(end-start)<=.0008)return end
  const next=start+(end-start)*(1-Math.exp(-clamp(finite(elapsedMs,16.67),1,350)/45))
  return Math.abs(end-next)<=.0008?end:next
}

export function scrollFrameElapsed(previousTimestamp,timestamp) {
  // The first frame after idle uses one nominal interval; a slow active frame
  // must use real elapsed time, not masquerade as a 60 Hz frame.
  return previousTimestamp===null?16.67:Math.max(1,finite(timestamp-previousTimestamp,16.67))
}

/** Limit drawing-buffer cost without reducing CSS size or camera framing. */
export function modelPixelRatio(width,height,deviceRatio=1,mobile=false) {
  const pixels=Math.max(1,width)*Math.max(1,height)
  return Math.min(Math.max(1,finite(deviceRatio,1)),mobile?1.25:1.5,Math.sqrt((mobile?900000:2000000)/pixels))
}

/** A nested scrolling/clipping ancestor breaks native viewport sticky. */
export function needsTransformPin(overflowModes) {
  return overflowModes.some(mode=>/^(auto|scroll|hidden|overlay)$/.test(mode))
}

// Screen occupancy, not a nominal dolly factor, defines the editorial shot.
export function productShotCoverage(progress){
  const p=clamp(finite(progress,0),0,1)
  const shots=[.60,.67,.83,.68,.60]
  const i=Math.min(3,Math.floor(p*4)),t=p*4-i,e=t*t*(3-2*t)
  return shots[i]+(shots[i+1]-shots[i])*e
}
// Reduced-motion product frame has no editorial crop and must satisfy the
// ordinary .62 coverage floor. Preserve all larger frames and cap correction.
export function staticProductZoom(coverage){
  return Number.isFinite(coverage)&&coverage>0&&coverage<.64?Math.min(1.2,.64/coverage):1
}
// The noncompact centered film's actual projected extent may be below the
// audit's .62 floor even when the safe distance track is valid. Correct only
// the optical projection, not the model geometry, scroll track or camera path.
// The quadratic shoulder is C1-continuous at .62 and .66, so the correction
// releases without a visible step. Recentring occurs after the correction.
export function centeredFilmZoom(coverage){
  if(!Number.isFinite(coverage)||coverage<=0||coverage>=.66)return 1
  const target=coverage<=.62?.64:.64+(coverage-.62)**2/.08
  return Math.min(1.25,target/coverage)
}
/** Camera distance is planned once per viewport, never fitted afresh on scroll. */
export function stableFilmCameraTrack(corners,yaw,pitch,start,turn,aspect,fov=38,direction='legacy'){
  const radians=Math.PI/180
  const tv=Math.tan(fov*radians/2),th=tv*aspect
  // CinemaModel applies filmCameraPose to every stable-camera frame, including
  // legacy exports. Fit against the same pose and dolly multiplier so the
  // runtime cannot zoom the model below the promised coverage after fitting.
  const count=Math.max(direction==='compact-product'?361:121,Math.ceil(Math.abs(turn))+1)
  const samples=Array.from({length:count},(_,i)=>{
    const pose=filmCameraPose(i/(count-1),direction)
    const distanceScale=pose.distance
    const cy=Math.cos((yaw+pose.yaw)*radians)
    const sy=Math.sin((yaw+pose.yaw)*radians)
    const cp=Math.cos((pitch+pose.pitch)*radians)
    const sp=Math.sin((pitch+pose.pitch)*radians)
    const angle=start+turn*i/(count-1)
    const points=corners.map(corner=>{
      const [rx,y,rz]=filmObjectPoint(corner,angle,turn===0?{}:pose)
      return [rx*cy-rz*sy,-rx*sy*sp+y*cp-rz*cy*sp,rx*sy*cp+y*sp+rz*cy*cp]
    })
    const actualFit=Math.max(.15,...points.map(([x,y,z])=>z+Math.max(Math.abs(x)/(th*.84),Math.abs(y)/(tv*.84),.15)))
    return {points,fit:actualFit/distanceScale,distanceScale}
  })
  const coverage=(sample,distance)=>{
    const effectiveDistance=distance*sample.distanceScale
    const x=sample.points.map(p=>p[0]/((effectiveDistance-p[2])*th))
    const y=sample.points.map(p=>p[1]/((effectiveDistance-p[2])*tv))
    return Math.max(Math.max(...x)-Math.min(...x),Math.max(...y)-Math.min(...y))/2
  }
  if(direction==='compact-product'){
    // Fit the projected bounding-box extent directly. Runtime recenters that
    // same box, so an off-axis bounding box need not waste screen space.
    const distances=samples.map((sample,i)=>{
      const target=productShotCoverage(i/(samples.length-1))
      let lo=Math.max(.15,...sample.points.map(p=>p[2]+.15))/sample.distanceScale
      let hi=Math.max(sample.fit*2,lo*2)
      while(coverage(sample,hi)>target&&hi<1e6)hi*=2
      for(let k=0;k<32;k++){
        const mid=(lo+hi)/2
        if(coverage(sample,mid)>target)lo=mid;else hi=mid
      }
      return hi
    })
    return {distances,mode:'track',shotCoverage:true,minCoverage:Math.min(...samples.map((s,i)=>coverage(s,distances[i])))}
  }
  const peak=Math.max(...samples.map(s=>s.fit))*1.005
  // Prefer one constant distance. For unusually narrow silhouettes, retain
  // enough coverage using a smoothly varying, conservative distance envelope.
  // The browser contract requires at least .62 projected coverage on ordinary
  // Hero frames; .58 was below that contract and let valid-looking assets fail
  // only after the expensive browser audit.
  const minimumCoverage=.62
  const base=samples.map((s,i)=>{
    const window=samples.slice(Math.max(0,i-5),i+6)
    return Math.max(s.fit,window.reduce((n,x)=>n+x.fit,0)/window.length)*1.005
  })
  let blend=1
  for(let i=0;i<samples.length;i++){
    const s=samples[i]
    if(coverage(s,peak)>=minimumCoverage)continue
    let lo=s.fit*1.005,hi=peak
    for(let k=0;k<24;k++){const mid=(lo+hi)/2;if(coverage(s,mid)>=minimumCoverage)lo=mid;else hi=mid}
    base[i]=Math.min(base[i],lo)
    if(peak>base[i])blend=Math.min(blend,clamp((lo-base[i])/(peak-base[i]),0,1))
  }
  const distances=base.map(x=>x+(peak-x)*blend)
  const minCoverage=Math.min(...samples.map((s,i)=>coverage(s,distances[i])))
  return {distances,mode:blend===1?'fixed':'track',minCoverage}
}

export function filmCameraDistance(track,progress){
  const index=clamp(progress,0,1)*(track.distances.length-1)
  const a=Math.floor(index),b=Math.min(a+1,track.distances.length-1)
  return track.distances[a]+(track.distances[b]-track.distances[a])*(index-a)
}

// Pointer presence is additive to the scroll film, never a second timeline.
export function filmPointerTarget(x,y,rect) {
  if(!rect||!(rect.width>0&&rect.height>0)||!Number.isFinite(x)||!Number.isFinite(y))return [0,0]
  return [clamp((x-rect.left)/rect.width*2-1,-1,1),clamp((y-rect.top)/rect.height*2-1,-1,1)]
}
export function easeFilmPointer(current,target,elapsed) {
  const end=clamp(finite(target,0),-1,1),start=clamp(finite(current,0),-1,1)
  const next=start+(end-start)*(1-Math.exp(-clamp(finite(elapsed,16.67),1,350)/100))
  return Math.abs(next-end)<.003?end:next
}
/** Fit the rotated model at a fixed scroll-owned distance.
 * Attenuate pointer orbit, not the underlying camera distance, if unsafe.
 */
export function filmPointerOrbit(points,yaw,pitch,distance,aspect,fov,x,y,direction='legacy') {
  const radians=Math.PI/180
  const dx=clamp(finite(x,0),-1,1)*(direction==='large-static'?2.5:5)*radians
  const dy=clamp(finite(y,0),-1,1)*-2*radians
  if(!dx&&!dy)return [0,0]
  const tv=Math.tan(fov*radians/2),th=tv*aspect
  if(!(distance>0&&tv>0&&th>0))return [0,0]
  for(const amount of [1,.75,.5,.25]){
    const a=yaw+dx*amount,b=pitch+dy*amount
    const cy=Math.cos(a),sy=Math.sin(a),cp=Math.cos(b),sp=Math.sin(b)
    const xs=[],ys=[]
    let safe=true
    for(const [px,py,pz] of points){
      const depth=distance-(px*sy*cp+py*sp+pz*cy*cp)
      if(!(depth>.02)){safe=false;break}
      xs.push((px*cy-pz*sy)/(depth*th))
      ys.push((-px*sy*sp+py*cp-pz*cy*sp)/(depth*tv))
    }
    const coverage=Math.max(Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys))/2
    if(safe&&coverage>=.55&&coverage<=.94)return [dx*amount,dy*amount]
  }
  return [0,0]
}


// Reversible editorial atmosphere; no independent animation loop.
export function filmAtmosphere(progress,direction='universal',reduced=false){
  const p=reduced?0:clamp(finite(progress,0),0,1)
  const frames=[[.24,50,42,.35,0,0,.08],[.65,72,43,.23,-7,.16,.03],[.87,40,52,.08,0,.05,.02],[.76,28,40,.28,7,.55,.04],[.42,50,45,.42,0,.10,.34]]
  const i=Math.min(3,Math.floor(p*4)),t=p*4-i,e=t*t*(3-2*t)
  const [glow,x,y,word,drift,halo,fade]=frames[i].map((v,j)=>v+(frames[i+1][j]-v)*e)
  const looks={
    'large-static':[.65,.12,.65,0, .35],
    'large-dynamic':[1,.70,.18,0,.8],
    'compact-product':[1,.30,.15,1,.65],
    organic:[.75,.10,.55,.3,.2],
    abstract:[1,.62,.08,.8,.85],
    'human-scale':[.8,.24,.55,.1,.4],
    universal:[.7,.16,.3,.15,.25],
    legacy:[1,.16,.3,1,.25]
  }
  const [strength,beamStrength,horizonStrength,haloStrength,wordStrength]=looks[direction]||looks.universal
  const sweep=Math.sin(Math.PI*p)
  return {glow:glow*strength,x,y,word:word*wordStrength,drift,halo:halo*haloStrength,fade,
    beam:beamStrength*sweep,horizon:horizonStrength*(.35+.65*sweep),sweepX:18+64*p,
    phase:Math.min(4,Math.floor(p*4+.5))}

}
