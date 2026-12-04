import test from 'node:test'
import assert from 'node:assert/strict'
import {
  MOTION_PRESETS, LIGHTING_PRESETS, presetShots, heroMotionShots, cameraTrackProgress,
  heroFilmProgress, pinnedFilmFrame, centeredViewOffset, smoothScrollProgress,
  scrollFrameElapsed, modelPixelRatio, needsTransformPin, stableFilmCameraTrack,
  filmCameraDistance, filmCameraPose, filmCaptionOpacity, resolvedFilmDirection,
  clampFilmCompositionShift, filmPointerTarget, easeFilmPointer, filmPointerOrbit, filmAtmosphere, filmObjectPoint, productShotCoverage, editorialFrame, editorialProjectionShift, premiumProductFrame, staticProductZoom, centeredFilmZoom, directorPoints, directorFocus, directorReframe,
} from './cinematic-motion.js'

test('all presets are bounded, deterministic and genuinely distinct',()=>{
  const signatures=new Set()
  for(const name of MOTION_PRESETS.filter(n=>n!=='custom')){
    const shots=presetShots(name,225)
    assert.equal(shots[0].yaw,225)
    assert.equal(shots[0].at,0)
    assert.equal(shots.at(-1).at,1)
    assert.ok(shots.every((s,i)=>i===0||s.at>shots[i-1].at))
    assert.ok(shots.every(s=>Number.isFinite(s.yaw)&&s.distance>=.72&&s.distance<=1.35))
    assert.equal(JSON.stringify(shots),JSON.stringify(presetShots(name,225)))
    signatures.add(JSON.stringify(shots))
  }
  assert.equal(signatures.size,11)
  assert.equal(Object.keys(LIGHTING_PRESETS).length,5)
})
test('object turn and light sweep need no camera yaw change',()=>{
  const turn=presetShots('turntable',135)
  assert.ok(turn.every(s=>s.yaw===135))
  assert.equal(turn.at(-1).modelYaw,180)
  const light=presetShots('light_sweep',45)
  assert.ok(light.every(s=>s.yaw===45&&s.modelYaw===0))
  assert.notEqual(light[0].light,light[1].light)
  assert.deepEqual(presetShots('custom'),[])
})
test('invalid inputs and intensity bounds',()=>{
  const shots=presetShots('orbit_soft',Infinity,NaN)
  assert.equal(shots[0].yaw,50)
  assert.equal(presetShots('turntable',0,100).at(-1).modelYaw,225)
  assert.equal(presetShots('turntable',0,-100).at(-1).modelYaw,45)
})

test('primary hero gets a readable relative turn even when camera and object cancel',()=>{
  const weak=[{at:0,yaw:135,modelYaw:0},{at:1,yaw:145,modelYaw:10}]
  const shots=heroMotionShots(weak,135)
  assert.equal(shots[0].yaw,135)
  assert.ok(Math.abs((shots.at(-1).yaw-shots.at(-1).modelYaw)-(shots[0].yaw-shots[0].modelYaw))>=60)
  assert.equal(heroMotionShots(presetShots('orbit_dramatic',135),135).at(-1).yaw,-20)
})
test('sticky track progresses across its actual visible travel',()=>{
  assert.equal(cameraTrackProgress(64,1600,900,true,64),0)
  assert.equal(cameraTrackProgress(-700,1600,900,true,64),1)
  assert.ok(cameraTrackProgress(-250,900,900,false,0)>.5)
})

test('film has an opening act and reversible motion',()=>{
  const at=y=>heroFilmProgress(-y,3000,1000)
  assert.deepEqual(at(0),{progress:0,motion:0,reveal:0})
  assert.equal(at(500).reveal,0)
  assert.ok(at(1000).reveal>0&&at(1000).motion<1)
  assert.deepEqual(at(2000),{progress:1,motion:1,reveal:1})
  assert.ok(at(500).motion<at(1000).motion)
})

test('full viewport pin, five captions, full turn and release',()=>{
  const at=(y,turn=360)=>pinnedFilmFrame(-y,3600,900,turn)
  for(const y of [0,450,900,1350,1800,2250,2700])assert.equal(-y+at(y).offset,0)
  assert.equal(at(0).angle,0)
  assert.equal(at(2700).angle,360)
  assert.equal(at(3000).offset,2700)
  assert.equal(-3000+at(3000).offset,-300)
  assert.ok(at(900).angle<at(1800).angle)
})

test('compact-product drift is clamped before it can clip the viewport',()=>{
  const halfExtent=.8956,requested=-.065
  const shift=clampFilmCompositionShift(requested,halfExtent)
  assert.ok(Math.abs(shift)<Math.abs(requested))
  assert.ok(halfExtent+2*Math.abs(shift)<=1+1e-9)
  assert.ok(2*Math.abs(shift)>.1,'preserve the audited horizontal motion beat')
  assert.ok(Math.abs(shift+.0522)<1e-9)
  assert.ok(Math.abs(clampFilmCompositionShift(.035,.98)-.01)<1e-12)
  assert.ok(Math.abs(clampFilmCompositionShift(.035,.95)-.025)<1e-12)
})

test('film camera performs a reversible orbit, dolly and light sweep',()=>{
  const poses=[0,.25,.5,.75,1].map(filmCameraPose)
  assert.equal(poses[0].yaw,0)
  assert.equal(poses[4].yaw,0)
  assert.ok(poses.some(p=>Math.abs(p.yaw)>5))
  assert.ok(poses.some(p=>Math.abs(p.pitch)>1))
  assert.ok(poses.some(p=>Math.abs(p.light)>15))
  assert.ok(poses.every(p=>p.distance>=1.05&&p.distance<=1.12))
  assert.deepEqual(filmCameraPose(.25),filmCameraPose(.25))
})

test('geometry guards the directed preset and stationary objects keep a finite camera track',()=>{
  assert.equal(resolvedFilmDirection('large-static',[4,3,2]),'large-static')
  assert.equal(resolvedFilmDirection('compact-product',[.01,2,1]),'universal')
  assert.equal(resolvedFilmDirection('invalid',[1,1,1]),'universal')
  assert.deepEqual(pinnedFilmFrame(-100,300,100,0).angle,0)
  assert.notEqual(filmCameraPose(.25,'large-static').yaw,filmCameraPose(.25,'compact-product').yaw)
  const corners=[-1,1].flatMap(x=>[-1,1].flatMap(y=>[-1,1].map(z=>[x,y,z])))
  const track=stableFilmCameraTrack(corners,40,12,0,0,.8,38,'large-static')
  assert(track.distances.every(distance=>Number.isFinite(distance)&&distance>0))
})

test('stable film camera includes the runtime dolly in its projected coverage guarantee',()=>{
  const dimensions=[[1,.38,.45],[.3,.25,1],[.33,1,.62],[1,1,.18],[.18,.8,1],[.36,1,.36]]
  const viewports=[[360/800,360],[390/844,390],[834/1112,834],[1440/900,1440],[1100/540,1100]]
  const direction='compact-product',turn=120
  const radians=Math.PI/180,tv=Math.tan(38*radians/2)
  for(const dims of dimensions){
    const corners=[-1,1].flatMap(x=>[-1,1].flatMap(y=>[-1,1].map(z=>[x*dims[0],y*dims[1],z*dims[2]])))
    for(const [aspect,viewportWidth] of viewports)for(const opening of [0,45,135,225]){
      const th=tv*aspect
      const track=stableFilmCameraTrack(corners,opening,14,0,turn,aspect,38,direction)
      const coverage=[]
      for(let i=0;i<=240;i++){
        const progress=i/240,pose=filmCameraPose(progress,direction)
        const cy=Math.cos((opening+pose.yaw)*radians),sy=Math.sin((opening+pose.yaw)*radians)
        const cp=Math.cos((14+pose.pitch)*radians),sp=Math.sin((14+pose.pitch)*radians)
        const points=corners.map(corner=>{
          const [rx,y,rz]=filmObjectPoint(corner,turn*progress,pose)
          return [rx*cy-rz*sy,-rx*sy*sp+y*cp-rz*cy*sp,rx*sy*cp+y*sp+rz*cy*cp]
        })
        const distance=filmCameraDistance(track,progress)*pose.distance
        const xs=points.map(p=>p[0]/((distance-p[2])*th))
        const ys=points.map(p=>p[1]/((distance-p[2])*tv))
        const extentX=(Math.max(...xs)-Math.min(...xs))/2
        const extentY=(Math.max(...ys)-Math.min(...ys))/2
        const horizontalShift=clampFilmCompositionShift(pose.shift||0,extentX)
        const verticalShift=clampFilmCompositionShift(.035,extentY)
        assert.ok(extentX+2*Math.abs(horizontalShift)<=1+1e-6,'horizontal product drift clips at aspect '+aspect)
        assert.ok(extentY+2*Math.abs(verticalShift)<=1+1e-6,'vertical product drift clips at aspect '+aspect)
        assert.ok(Math.min(...points.map(p=>distance-p[2]))>.01,'model crosses the camera near plane at aspect '+aspect)
        coverage.push(Math.max(extentX,extentY))
      }
      assert.ok(Math.min(...coverage)>=.55,`coverage dropped below browser acceptance: ${Math.min(...coverage)} at aspect ${aspect}`)
      assert.ok(Math.max(...coverage)<=.86,`camera fit must reserve room for product drift at aspect ${aspect}: ${Math.max(...coverage)}`)
      assert.ok(track.minCoverage>=.58-1e-6)
    }
  }
})

test('five subtitle beats are distinct at the five film checkpoints and reverse cleanly',()=>{
  const beats=[[0,.18],[.20,.38],[.40,.58],[.60,.78],[.80,1]]
  const visible=(p)=>beats.map(([a,b])=>filmCaptionOpacity(p,a,b)>.95)
  assert.deepEqual(visible(0),[true,false,false,false,false])
  assert.deepEqual(visible(.25),[false,true,false,false,false])
  assert.deepEqual(visible(.5),[false,false,true,false,false])
  assert.deepEqual(visible(.75),[false,false,false,true,false])
  assert.deepEqual(visible(1),[false,false,false,false,true])
  for(const [a,b] of beats){
    const middle=(a+b)/2
    assert.ok(filmCaptionOpacity(middle,a,b)>.99)
    if(a>0)assert.ok(filmCaptionOpacity(a,a,b)<.05)
    if(b<1)assert.ok(filmCaptionOpacity(b,a,b)<.05)
  }
  assert.ok(filmCaptionOpacity(.18,0,.18)<.05)
  assert.ok(filmCaptionOpacity(.20,0,.18)<.05)
  assert.ok(filmCaptionOpacity(.25,.20,.38)>.99)
})

test('360 degrees is the default compact film limit on desktop and mobile',()=>{
  for(const [viewport,ratio] of [[900,2.2],[844,1.8],[540,2.2]]){
    const height=viewport*ratio,travel=height-viewport
    const at=f=>pinnedFilmFrame(-travel*f,height,viewport,360,true)
    for(const f of [0,.25,.5,.75,1]){
      assert.ok(Math.abs(at(f).angle-360*f)<1e-8)
      assert.ok(Math.abs(at(f).offset-travel*f)<1e-8)
    }
    assert.ok(Math.abs(at(1.2).offset-travel)<1e-8)
    assert.ok(Math.abs(at(1.2).angle-360)<1e-8)
  }
})

test('scroll easing converges in both directions without overshoot or endless RAF',()=>{
  let x=0,frames=0
  while(x!==1&&frames++<100)x=smoothScrollProgress(x,1,16.67)
  assert.equal(x,1);assert.ok(frames<30)
  frames=0
  while(x!==0&&frames++<100)x=smoothScrollProgress(x,0,16.67)
  assert.equal(x,0);assert.ok(frames<30)
  assert.equal(smoothScrollProgress(.5,.5,16),.5)
  assert.ok(Math.abs(smoothScrollProgress(smoothScrollProgress(0,1,16),1,16)-smoothScrollProgress(0,1,32))<1e-10)
})
test('stable camera fit preserves the room required for compact-product drift',()=>{
  const extent=.84,shift=clampFilmCompositionShift(.065,extent)
  assert.equal(shift,.065)
  assert.ok(extent+2*Math.abs(shift)<1)
})

test('drawing buffer is bounded and CSS viewport is independent of DPR',()=>{
  for(const [w,h,dpr,mobile] of [[1440,900,2,false],[3840,2160,2,false],[390,844,3,true],[760,1000,3,true]]){
    const ratio=modelPixelRatio(w,h,dpr,mobile)
    assert.ok(w*h*ratio*ratio<=(mobile?900000:2000000)+1e-6)
    assert.ok(ratio<=(mobile?1.25:1.5))
  }
  assert.equal(modelPixelRatio(390,844,1,true),1)
})
test('native sticky is preferred unless a nested ancestor creates a scroll container',()=>{
  assert.equal(needsTransformPin(['visible','clip']),false)
  for(const mode of ['auto','scroll','hidden','overlay'])assert.equal(needsTransformPin(['visible',mode]),true)
})

test('slow active GPU frames use real elapsed time and settle within bounded wall time',()=>{
  assert.equal(scrollFrameElapsed(null,5000),16.67)
  assert.equal(scrollFrameElapsed(5000,5200),200)
  assert.equal(scrollFrameElapsed(5200,5600),400)
  for(const gap of [16.67,33,64,100,150,200,350,500]){
    for(const [start,target] of [[0,1],[1,0],[.25,.875]]){
      let current=start,elapsed=0,previous=null
      while(current!==target&&elapsed<2000){
        current=smoothScrollProgress(current,target,scrollFrameElapsed(previous,elapsed))
        previous=elapsed
        elapsed+=gap
      }
      assert.equal(current,target)
      assert.ok(elapsed<=350+2*gap,'slow active frames must not prolong easing')
    }
  }
})

test('stable film camera prefers fixed distance and preserves framing for narrow models',()=>{
  for(const dims of [[1,.38,.45],[.45,.38,1],[.3,.25,1],[1,.95,1],[.4,1,.4]]){
    const corners=[-1,1].flatMap(x=>[-1,1].flatMap(y=>[-1,1].map(z=>[x*dims[0],y*dims[1],z*dims[2]])))
    for(const aspect of [1440/900,390/844,1100/540]){
      const track=stableFilmCameraTrack(corners,225,14,0,180,aspect)
      assert.ok(track.distances.every(Number.isFinite))
      assert.ok(track.minCoverage>=.55)
      assert.ok(track.distances.slice(1).every((d,i)=>Math.abs(d-track.distances[i])/track.distances[i]<.035))
      if(track.mode==='fixed')assert.ok(track.distances.every(d=>Math.abs(d-track.distances[0])<1e-8))
      assert.equal(filmCameraDistance(track,0),track.distances[0])
      assert.equal(filmCameraDistance(track,1),track.distances.at(-1))
    }
  }
})

test('ordinary hero camera never plans below the browser framing contract',()=>{
  const corners=[-1,1].flatMap(x=>[-1,1].flatMap(y=>[-1,1].map(z=>[x,y,z])))
  const track=stableFilmCameraTrack(corners,40,12,0,120,1440/900,38,'large-static')
  assert.ok(track.minCoverage>=.62-1e-6)
})

// Pointer targets settle at exact endpoints and are independent of scroll progress.
test('pointer input is bounded and returns to neutral',()=>{
  const rect={left:0,top:0,width:1000,height:500}
  assert.deepEqual(filmPointerTarget(500,250,rect),[0,0])
  assert.deepEqual(filmPointerTarget(2000,-10,rect),[1,-1])
  assert.deepEqual(filmPointerTarget(NaN,0,rect),[0,0])
  for(const gap of [16.67,33,150,350]){
    let v=0,frames=0
    while(v!==1&&frames++<100)v=easeFilmPointer(v,1,gap)
    assert.equal(v,1)
    frames=0
    while(v!==0&&frames++<100)v=easeFilmPointer(v,0,gap)
    assert.equal(v,0)
    assert.ok(frames<50)
  }
})
test('pointer orbit is bounded and rejects unsafe projection',()=>{
  const corners=[-1,1].flatMap(x=>[-1,1].flatMap(y=>[-1,1].map(z=>[x,y*.4,z*.5])))
  const p=filmPointerOrbit(corners,.7,.2,2.7,1.6,38,1,-1,'large-dynamic')
  assert.ok(p[0]>0&&p[0]<=5*Math.PI/180)
  assert.ok(p[1]>0&&p[1]<=2*Math.PI/180)
  assert.deepEqual(filmPointerOrbit(corners,.7,.2,2.7,1.6,38,0,0),[0,0])
  assert.deepEqual(filmPointerOrbit(corners,.7,.2,.01,1.6,38,1,1),[0,0])
})

test('director has seven distinct reversible five-shot profiles with bounded light and camera',()=>{
  const directions=['large-static','large-dynamic','compact-product','organic','abstract','human-scale','universal']
  const sequences=directions.map(direction=>{
    const poses=Array.from({length:101},(_,i)=>filmCameraPose(i/100,direction))
    assert.deepEqual(poses,Array.from({length:101},(_,i)=>filmCameraPose((100-i)/100,direction)).reverse())
    for(const pose of poses){
      assert.ok(Object.values(pose).every(Number.isFinite))
      assert.ok(pose.distance>=(direction==='compact-product'?0.94:direction==='large-dynamic'?1.01:1.03)-1e-9&&pose.distance<=1.10)
      assert.ok(pose.keyGain>=.84&&pose.keyGain<=1.15)
      assert.ok(Math.abs(pose.shift)<=.065)
    }
    assert.ok(poses[50].distance<poses[0].distance)
    assert.equal(poses[100].keyGain,1)
    return JSON.stringify(poses)
  })
  assert.equal(new Set(sequences).size,directions.length)
  assert.equal(filmCameraPose(.25,'legacy').keyGain,undefined)
})

test('director camera fits stationary and rotating subjects on mobile and desktop',()=>{
  const cases=[['large-static',0,[1,.6,.7]],['large-dynamic',90,[1,.35,.5]],['compact-product',150,[.35,1,.6]],['organic',25,[.5,1,.5]],['abstract',150,[1,.5,.3]],['human-scale',45,[1,.8,.6]],['universal',0,[.1,1,.4]]]
  for(const [direction,turn,dims] of cases){
    const corners=[-1,1].flatMap(x=>[-1,1].flatMap(y=>[-1,1].map(z=>[x*dims[0],y*dims[1],z*dims[2]])))
    for(const aspect of [.45,.75,834/1112,1024/768,1.6,2]){
      const track=stableFilmCameraTrack(corners,45,14,0,turn,aspect,38,direction)
      assert.ok(track.distances.every(v=>Number.isFinite(v)&&v>0))
      assert.ok(track.minCoverage>=.58-1e-6,direction+' '+aspect)
      const radians=Math.PI/180,tv=Math.tan(38*radians/2),th=tv*aspect
      for(let i=0;i<=240;i++){
        const p=i/240,pose=filmCameraPose(p,direction),d=filmCameraDistance(track,p)*pose.distance
        const cy=Math.cos((45+pose.yaw)*radians),sy=Math.sin((45+pose.yaw)*radians)
        const cp=Math.cos((14+pose.pitch)*radians),sp=Math.sin((14+pose.pitch)*radians)
        const points=corners.map(corner=>{const [rx,y,rz]=filmObjectPoint(corner,turn*p,turn===0?{}:pose);return [rx*cy-rz*sy,-rx*sy*sp+y*cp-rz*cy*sp,rx*sy*cp+y*sp+rz*cy*cp]})
        assert.ok(points.every(v=>d-v[2]>.01))
        const xs=points.map(v=>v[0]/((d-v[2])*th)),ys=points.map(v=>v[1]/((d-v[2])*tv))
        const ex=(Math.max(...xs)-Math.min(...xs))/2,ey=(Math.max(...ys)-Math.min(...ys))/2
        assert.ok(Math.max(ex,ey)<=.86,direction+' clipping '+aspect)
        assert.ok(Math.max(ex,ey)>=.55,direction+' coverage '+aspect)
      }
    }
  }
})

test('editorial atmosphere is bounded, reversible and static with reduced motion',()=>{
  const poses=Array.from({length:101},(_,i)=>filmAtmosphere(i/100,'compact-product'))
  assert.deepEqual(poses,Array.from({length:101},(_,i)=>filmAtmosphere((100-i)/100,'compact-product')).reverse())
  for(const a of poses){
    assert.ok(Object.values(a).every(Number.isFinite))
    for(const k of ['glow','word','halo','fade'])assert.ok(a[k]>=0&&a[k]<=1)
    assert.ok(Math.abs(a.drift)<=7)
  }
  assert.ok(poses[50].glow>poses[0].glow)
  assert.ok(poses[75].halo>poses[0].halo)
  assert.deepEqual(filmAtmosphere(.9,'compact-product',true),poses[0])
})

test('product detail dolly is stronger while opening and finale return to wide',()=>{
 const first=filmCameraPose(0,'compact-product'),detail=filmCameraPose(.5,'compact-product'),last=filmCameraPose(1,'compact-product')
 assert.ok(first.distance/detail.distance>1.1)
 assert.equal(first.distance,last.distance)
 assert.ok(detail.distance<filmCameraPose(.25,'compact-product').distance)
})

test('object choreography has true pitch and roll only for appropriate subjects',()=>{
  const pose=filmCameraPose(.25,'compact-product')
  assert.ok(Math.abs(pose.tiltPitch)>=5&&Math.abs(pose.tiltRoll)>=9)
  const v=filmObjectPoint([0,1,0],0,pose)
  assert.ok(Math.abs(v[0])>.1&&Math.abs(v[2])>.08)
  assert.ok(Math.abs(Math.hypot(...v)-1)<1e-10)
  const r=filmObjectPoint([1,0,0],90,{tiltPitch:90,tiltRoll:90})
  assert.ok(Math.abs(r[0]+1)<1e-10&&Math.abs(r[1])<1e-10&&Math.abs(r[2])<1e-10)
  for(const name of ['large-static','large-dynamic','human-scale','universal','legacy']){
    for(const p of [0,.25,.5,.75,1]){
      const q=filmCameraPose(p,name)
      assert.equal(q.tiltPitch||0,0);assert.equal(q.tiltRoll||0,0)
    }
  }
  for(const p of [0,1])assert.deepEqual(filmObjectPoint([1,2,3],0,filmCameraPose(p,'compact-product')),[1,2,3])
})
test('atmosphere distinguishes buildings, vehicles and compact products',()=>{
 const names=['large-static','large-dynamic','compact-product','organic','abstract','human-scale','universal']
 assert.equal(new Set(names.map(n=>JSON.stringify(filmAtmosphere(.75,n)))).size,names.length)
 assert.equal(filmAtmosphere(.75,'large-static').halo,0)
 assert.ok(filmAtmosphere(.75,'large-dynamic').beam>filmAtmosphere(.75,'compact-product').beam)
 assert.ok(filmAtmosphere(.75,'large-static').horizon>filmAtmosphere(.75,'compact-product').horizon)
 for(const n of names)for(let i=0;i<=100;i++){
   const a=filmAtmosphere(i/100,n)
   for(const k of ['beam','horizon','halo','glow','word','fade'])assert.ok(a[k]>=0&&a[k]<=1)
   assert.ok(a.sweepX>=18&&a.sweepX<=82)
 }
})

test('product film actually changes projected size between wide and detail shots',()=>{
 const dimsList=[[.33,1,.62],[1,.38,.45],[1,1,.18],[.18,.8,1],[.36,1,.36]]
 const rad=Math.PI/180,tv=Math.tan(38*rad/2)
 for(const dims of dimsList)for(const aspect of [.45,.75,1.6,2])for(const opening of [0,45,135,225]){
   const corners=[-1,1].flatMap(x=>[-1,1].flatMap(y=>[-1,1].map(z=>[x*dims[0],y*dims[1],z*dims[2]])))
   const track=stableFilmCameraTrack(corners,opening,14,0,150,aspect,38,'compact-product')
   assert.equal(track.shotCoverage,true)
   const sizes=[0,.25,.5,.75,1].map(p=>{
     const pose=filmCameraPose(p,'compact-product'),d=filmCameraDistance(track,p)*pose.distance
     const cy=Math.cos((opening+pose.yaw)*rad),sy=Math.sin((opening+pose.yaw)*rad)
     const cp=Math.cos((14+pose.pitch)*rad),sp=Math.sin((14+pose.pitch)*rad)
     const points=corners.map(v=>{const [x,y,z]=filmObjectPoint(v,150*p,pose);return [x*cy-z*sy,-x*sy*sp+y*cp-z*cy*sp,x*sy*cp+y*sp+z*cy*cp]})
     const xs=points.map(v=>v[0]/((d-v[2])*tv*aspect)),ys=points.map(v=>v[1]/((d-v[2])*tv))
     const extent=Math.max(Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys))/2
     assert.ok(Math.abs(extent-productShotCoverage(p))<.003)
     return extent
   })
   assert.ok(sizes[2]/sizes[0]>1.35)
   assert.ok(Math.abs(sizes[4]-sizes[0])<.003)
 }
})

test('editorial safe zone preserves centered narrow products and fits broad objects',()=>{
 const desktop=[.34,.10,.96,.94],mobile=[.04,.10,.96,.60]
 const watch=editorialFrame(.22,.6,desktop,.5,.5)
 assert.equal(watch.scale,1);assert.equal(watch.x,.5)
 for(const zone of [desktop,mobile])for(const x of [.15,.3,.6,.83])for(const y of [.15,.4,.6,.83]){
   for(const preferred of [.35,.5,.65]){
     const f=editorialFrame(x,y,zone,preferred,.5,zone===mobile)
     assert.ok(f.scale>0&&f.scale<=1)
     assert.ok(f.x-x*f.scale/2>=zone[0]-1e-8&&f.x+x*f.scale/2<=zone[2]+1e-8)
     assert.ok(f.y-y*f.scale/2>=zone[1]-1e-8&&f.y+y*f.scale/2<=zone[3]+1e-8)
   }
 }
 const wide=editorialFrame(.22,.60,mobile,.5,.35,true),detail=editorialFrame(.3,.83,mobile,.5,.35,true)
 assert.ok(.83*detail.scale>(.60*wide.scale)*1.3)
})

test('editorial projection converts downward screen Y to upward camera shift',()=>{
  // PerspectiveCamera.setViewOffset with a full-size subview changes NDC by
  // (-2*offsetX/w,+2*offsetY/h). AABB need not start centered.
  for(const [w,h] of [[390,844],[320,568],[834,1112],[1440,900]]){
    for(const frame of [{x:.5,y:.36},{x:.65,y:.4},{x:.42,y:.7},{x:.5,y:.5}]){
      const xs=[-.24,.38],ys=[-.4,.62]
      const [x,y]=centeredViewOffset(xs,ys,w,h)
      const [shift,verticalShift]=editorialProjectionShift(frame)
      const offsetX=x-shift*w,offsetY=y+verticalShift*h
      const screenX=xs.map(v=>(v-2*offsetX/w+1)/2)
      const screenY=ys.map(v=>(1-v-2*offsetY/h)/2)
      assert.ok(Math.abs((screenX[0]+screenX[1])/2-frame.x)<1e-10)
      assert.ok(Math.abs((screenY[0]+screenY[1])/2-frame.y)<1e-10)
    }
  }
})
test('AUREL mobile editorial regression: ten reported projections remain above copy',()=>{
  const w=390,h=844
  // Reproduce the measured projected widths/heights and safe zones from
  // camera-recovery-74b4c292c1284c25bc57d3b0cc802d02 on 390x844.
  const samples=[
    [0,.025,74.529,398.6212,315.471,684.3996,.77539],
    [.125,.10083,87.594,380.9816,302.406,638.064,.68721],
    [.25,.10083,87.204,379.0404,302.796,639.9208,.68721],
    [.375,.10083,86.775,377.1836,303.225,641.7776,.68721],
    [.5,.10083,86.424,375.4112,303.576,643.6344,.68721],
    [.625,.10083,88.725,378.0276,301.275,641.018,.68721],
    [.75,.10083,91.065,380.644,298.935,638.4016,.68721],
    [.875,.10083,92.937,381.91,297.063,637.0512,.68721],
    [1,.10083,94.848,383.2604,295.152,635.7852,.68721],
    [.25,.10083,87.204,379.0404,302.796,639.9208,.68721]
  ]
  for(const [fraction,top,l,t,r,b,scale] of samples){
    const zone=[.04,top,.96,.69183]
    const ex=(r-l)/w/scale,ey=(b-t)/h/scale
    const frame=editorialFrame(ex,ey,zone,.5,(zone[1]+zone[3])/2,true)
    const [sx,sy]=editorialProjectionShift(frame)
    // Project the centered extents through the exact full-size view offset.
    const xs=[-ex*frame.scale,ex*frame.scale],ys=[-ey*frame.scale,ey*frame.scale]
    const left=(1+xs[0]+2*sx)/2,right=(1+xs[1]+2*sx)/2
    const upper=(1-ys[1]-2*sy)/2,lower=(1-ys[0]-2*sy)/2
    assert.ok(left>=zone[0]-1e-7&&right<=zone[2]+1e-7)
    assert.ok(upper>=zone[1]-1e-7&&lower<=zone[3]+1e-7)
    assert.ok(lower*h<599.90625,'copy overlap at '+fraction)
    assert.ok(Math.abs((upper+lower)*h/2-(h-(t+b)/2))<.2)
  }
})

test('premium product shots deliver large visible zoom while preserving text space',()=>{
 const zone=[.405,.10,.96,.94]
 const first=premiumProductFrame(.23,.60,zone,0),mid=premiumProductFrame(.30,.83,zone,.5),last=premiumProductFrame(.23,.60,zone,1)
 assert.ok(first.scale*.60>=.77&&first.scale*.60<=.79)
 assert.ok(mid.scale*.83>=1.5&&mid.crop)
 assert.ok(mid.scale*.83/(first.scale*.60)>1.9)
 assert.deepEqual(first,last)
 for(let i=0;i<=200;i++){
  const p=i/200
  for(const [x,y] of [[.23,.6],[.30,.83],[.67,.42],[.83,.21],[.5,.75]]){
   const f=premiumProductFrame(x,y,zone,p),[sx,sy]=editorialProjectionShift(f)
   const left=.5+sx-x*f.scale/2,right=.5+sx+x*f.scale/2
   const top=.5-sy-y*f.scale/2,bottom=.5-sy+y*f.scale/2
   assert.ok(left>=zone[0]-1e-8&&right<=zone[2]+1e-8)
   assert.ok(top>=-.31&&bottom<=1.31)
   if(!f.crop)assert.ok(top>=zone[1]-1e-8&&bottom<=zone[3]+1e-8)
   assert.ok(f.scale>0&&f.scale<=2.5)
  }
 }
 const wide=premiumProductFrame(.83,.21,zone,.5)
 assert.equal(wide.crop,false)
 assert.ok(wide.scale<1)
})

test('director uses only bounded mesh metadata and deterministic geometry fallback',()=>{
 const box=(name,point,d=.2)=>({name,min:point.map(v=>v-d),max:point.map(v=>v+d)})
 const parts=[box('entire', [0,0,0],.99),box('WatchDial',[0,.2,.3],.3),box('crown',[.7,0,0],.15),box('bad',[5,0,0]),box('tiny',[0,0,0],.001)]
 const build=(p,d='compact-product',l='wristwatch')=>directorPoints(p,[-1,-1,-1],[1,1,1],d,l)
 const plan=build(parts)
 assert.equal(plan.mode,'metadata');assert.equal(plan.primary.kind,'dial');assert.equal(plan.secondary.kind,'crown')
 assert.equal(build([box('циферблат',[0,.2,.3],.3)],'compact-product','Часы').primary.kind,'dial')
 assert.deepEqual(plan,build(parts))
 assert.deepEqual(directorFocus(plan,0).point,plan.primary.point)
 assert.equal(directorFocus(plan,0).weight,0);assert.equal(directorFocus(plan,1).weight,0)
 assert.equal(directorFocus(plan,.5).weight,1);assert.deepEqual(directorFocus(plan,.75).point,plan.secondary.point)
 for(const [direction,label,names,kinds] of [
  ['large-dynamic','car',['FrontHeadlight','wheel'],['headlight','wheel']],
  ['large-static','villa',['entrance','facade'],['entrance','facade']],
  ['compact-product','perfume',['Label','cap'],['label','cap']],
  ['compact-product','smartphone',['display','camera'],['display','lens']]
 ]){
  const p=build([box(names[0],[0,.3,0]),box(names[1],[.5,-.4,0])],direction,label)
  // CamelCase "FrontHeadlight" is normalized.
  assert.equal(p.primary.kind,kinds[0]);assert.equal(p.secondary.kind,kinds[1])
 }
 const geom=build([box('Mesh_001',[.1,0,0])])
 assert.equal(geom.mode,'geometry');assert.equal(geom.primary.kind,'geometry')
 assert.equal(build([parts[0],parts[3],parts[4]]).mode,'center')
 assert.equal(build([]).mode,'center')
 assert.equal(directorPoints([],null,null,'compact-product').mode,'center')
 assert.equal(build(Array.from({length:257},(_,i)=>i===256?parts[1]:parts[0])).mode,'center')
})
test('point-directed macro crop is bounded, reversible and protects the text column',()=>{
 const zone=[.405,.10,.96,.94]
 let applied=0
 for(let i=0;i<=200;i++){
  const p=i/200,weight=directorFocus({primary:{kind:'dial',point:[0,0,0]},secondary:{kind:'crown',point:[.4,0,0]}},p).weight
  for(const [ex,ey] of [[.23,.6],[.3,.83],[.67,.42]])for(const rx of [-.25,0,.25])for(const ry of [-.4,0,.4]){
   const f=premiumProductFrame(ex,ey,zone,p),g=directorReframe(f,ex,ey,[rx,ry],zone,weight)
   assert.equal(g.scale,f.scale);assert.equal(g.crop,f.crop)
   assert.ok(g.x-ex*g.scale/2>=zone[0]-1e-8&&g.x+ex*g.scale/2<=zone[2]+1e-8)
   assert.ok(g.y-ey*g.scale/2>=(g.crop?-.31:zone[1])-1e-8&&g.y+ey*g.scale/2<=(g.crop?1.31:zone[3])+1e-8)
   if(g.applied){applied++;assert.ok(g.x+rx>=zone[0]&&g.x+rx<=zone[2]);assert.ok(g.y+ry>=zone[1]&&g.y+ry<=zone[3])}
   if(p===0||p===1)assert.equal(g.applied,false)
  }
 }
 assert.ok(applied>100)
})

test('reduced motion AMBRE NOIR opening meets ordinary framing without relaxing the audit',()=>{
 assert.ok(Math.abs(.60*staticProductZoom(.60)-.64)<1e-10)
 for(const x of [.55,.58,.60,.62,.64,.83,.98])assert.ok(x*staticProductZoom(x)>=.62&&x*staticProductZoom(x)<=.98)
 assert.equal(staticProductZoom(.83),1)
 assert.equal(staticProductZoom(NaN),1)
 assert.equal(staticProductZoom(0),1)
 assert.equal(staticProductZoom(.2),1.2)
})


test('noncompact centered projection corrects NORDVANT opening coverage without moving the camera',()=>{
  assert.ok(Math.abs(.6074*centeredFilmZoom(.6074)-.64)<1e-10)
  for(const c of [.55,.58,.6074,.62,.63,.64,.65,.66,.84,.98]){
    const zoom=centeredFilmZoom(c)
    assert.ok(zoom>=1&&zoom<=1.25)
    assert.ok(c*zoom>=.62&&c*zoom<=.98)
    if(c>=.66)assert.equal(zoom,1)
  }
  for(const boundary of [.62,.66]){
    const eps=1e-6,f=x=>x*centeredFilmZoom(x)
    assert.ok(Math.abs((f(boundary)-f(boundary-eps))/eps-(f(boundary+eps)-f(boundary))/eps)<.001)
  }
  assert.equal(centeredFilmZoom(0),1)
  assert.equal(centeredFilmZoom(NaN),1)
})

test('centered optical fit covers elongated truck and building boxes across responsive viewports',()=>{
  let lowest=1,largest=0,uncorrected=1;
  for(const dims of [[1,.25,.18],[.18,.25,1],[1,.38,.45],[.33,1,.62],[1,1,.18],[1,.8,1]]){
    const corners=[-1,1].flatMap(x=>[-1,1].flatMap(y=>[-1,1].map(z=>[x*dims[0],y*dims[1],z*dims[2]])))
    for(const direction of ['large-dynamic','large-static','legacy'])for(const aspect of [320/568,390/844,844/390,768/1024,834/1112,1024/768,1180/820,1366/1024,1440/900])for(const opening of [45,135,225]) {
      const turn=direction==='large-static'?0:180;
      const track=stableFilmCameraTrack(corners,opening,14,0,turn,aspect,38,direction);
      const r=Math.PI/180,tv=Math.tan(38*r/2),th=tv*aspect;
      for(let i=0;i<=240;i++){
        const p=i/240,pose=filmCameraPose(p,direction),d=filmCameraDistance(track,p)*pose.distance;
        const cy=Math.cos((opening+pose.yaw)*r),sy=Math.sin((opening+pose.yaw)*r),cp=Math.cos((14+pose.pitch)*r),sp=Math.sin((14+pose.pitch)*r);
        const points=corners.map(c=>{const [rx,y,rz]=filmObjectPoint(c,turn*p,turn===0?{}:pose);return [rx*cy-rz*sy,-rx*sy*sp+y*cp-rz*cy*sp,rx*sy*cp+y*sp+rz*cy*cp]});
        assert.ok(points.every(v=>d-v[2]>.01));
        const xs=points.map(v=>v[0]/((d-v[2])*th)),ys=points.map(v=>v[1]/((d-v[2])*tv));
        const coverage=Math.max(Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys))/2;
        uncorrected=Math.min(uncorrected,coverage)
        const corrected=coverage*centeredFilmZoom(coverage);
        lowest=Math.min(lowest,corrected);largest=Math.max(largest,corrected);
      }
    }
  }
  assert.ok(uncorrected<.62,'fixture must reproduce the old regression');
  assert.ok(lowest>=.62,'minimum coverage '+lowest);
  assert.ok(largest<=.86,'maximum coverage '+largest);
})
