import test from 'node:test';
import assert from 'node:assert/strict';
import { activePointerFrameValid } from './hero-pointer-probe.mjs';
import { inspectFilmActions } from './hero-actions-probe.mjs';
test('active pointer requires actual rendered motion and unchanged framing',()=>{
  const b={pose:'old',progress:0,yaw:0,frames:2,resizes:1,buffer:[1440,900]};
  const a={...b,pose:'new',enabled:'true',frames:3,clipped:'false',coverage:.75};
  assert.equal(activePointerFrameValid(a,b),true);
  for(const delta of [{pose:'old'},{frames:2},{clipped:'true'},{coverage:NaN},{coverage:.4},{progress:.1},{yaw:.1},{resizes:2},{buffer:[100,100]},{enabled:'false'}]){
    assert.equal(activePointerFrameValid({...a,...delta},b),false);
  }
});
test('revealed hero requires actual semantic target, visible text, bounds and pointer hit',()=>{
  const box=(left,top,right,bottom)=>({left,top,right,bottom,width:right-left,height:bottom-top});
  const node=(r,text='')=>({innerText:text,inert:false,parentElement:null,getClientRects:()=>[r],getBoundingClientRect:()=>r,style:{opacity:'1',display:'block',visibility:'visible',pointerEvents:'auto'}});
  const hero=node(box(0,0,1000,900)),screen=node(box(0,0,1000,900)),copy=node(box(100,80,900,300)),heading=node(box(150,90,850,160),'VORTEX'),a=node(box(400,200,600,250),'Collection'),target={matches:()=>true,dataset:{tnSection:'collection'}};
  hero.dataset={tnFilmActions:'1'};hero.querySelector=q=>q==='.hero-content'?copy:q==='.tn-film-screen'?screen:null;
  copy.parentElement=screen;screen.parentElement=hero;heading.parentElement=copy;a.parentElement=copy;
  copy.querySelector=()=>heading;copy.querySelectorAll=()=>[a];a.getAttribute=()=> '#collection';a.contains=n=>n===a;
  const previous=[globalThis.document,globalThis.innerHeight,globalThis.getComputedStyle];
  globalThis.innerHeight=900;globalThis.getComputedStyle=n=>n.style;
  globalThis.document={documentElement:{clientWidth:1000},getElementById:id=>id==='collection'?target:null,elementFromPoint:()=>a};
  try{
    assert.equal(inspectFilmActions(hero).cta,true);
    assert.equal(inspectFilmActions(hero).layout,true);
    a.style.opacity='0';assert.equal(inspectFilmActions(hero).cta,false);a.style.opacity='1';
    a.inert=true;assert.equal(inspectFilmActions(hero).cta,false);a.inert=false;
    document.elementFromPoint=()=>copy;assert.equal(inspectFilmActions(hero).cta,false);document.elementFromPoint=()=>a;
    target.dataset.tnSection='other';assert.equal(inspectFilmActions(hero).layout,false);target.dataset.tnSection='collection';
    a.getBoundingClientRect=()=>box(950,200,1150,250);assert.equal(inspectFilmActions(hero).cta,false);assert.equal(inspectFilmActions(hero).layout,false);
  }finally{[globalThis.document,globalThis.innerHeight,globalThis.getComputedStyle]=previous;}
});
