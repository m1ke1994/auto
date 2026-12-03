import test from 'node:test';
import assert from 'node:assert/strict';
import { zipSync, strToU8 } from '/opt/studio/node_modules/three/examples/jsm/libs/fflate.module.js';
import { candidateFiles, prepareCandidate } from './prepare-candidate.mjs';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const fixture=()=>Object.fromEntries(['index.html','package.json','vite.config.js','src/App.vue','src/main.js','src/components/CinemaModel.vue','src/cinematic-motion.js','public/tn-carousel-contract.json','MODEL_CREDITS.json','public/tn-models/test/model.gltf'].map(n=>[n,strToU8('fixture')]));
test('accepts trusted archive including carousel contract and deeply nested texture',()=>{
  const files=fixture();files['public/tn-models/test/'+('a'.repeat(100))+'/'+('b'.repeat(100))+'/texture.png']=strToU8('texture');
  assert.equal(Object.keys(candidateFiles(zipSync(files))).length,11);
});
test('rejects path traversal, case collisions, file-directory collisions and missing contract',()=>{
  for(const bad of ['../outside','/absolute','src/APP.vue','src/App.vue/child','src/__proto__']){
    assert.throws(()=>candidateFiles(zipSync({...fixture(),[bad]:strToU8('bad')})));
  }
  const files=fixture();delete files['public/tn-carousel-contract.json'];assert.throws(()=>candidateFiles(zipSync(files)),/missing/);
});
test('rejects excess entries and inflated size',()=>{
  const files=fixture();for(let i=0;i<180;i++)files['extra-'+i]=strToU8('x');assert.throws(()=>candidateFiles(zipSync(files)),/excessive/);
  assert.throws(()=>candidateFiles(zipSync({...fixture(),large:new Uint8Array(41*1024*1024)})),/expanded size/);
});
test('corrupt candidate does not contaminate the next fresh build workspace',()=>{
  const base=mkdtempSync(join(tmpdir(),'candidate-'));
  try{
    const archive=join(base,'candidate.zip'),runtime=join(base,'runtime'),root=join(base,'site');
    mkdirSync(runtime);mkdirSync(root);
    for(const n of ['CinemaModel.vue','cinematic-motion.js'])writeFileSync(join(runtime,n),'trusted');
    writeFileSync(archive,'broken');assert.throws(()=>prepareCandidate(archive,root,runtime));
    writeFileSync(archive,zipSync(fixture()));prepareCandidate(archive,root,runtime);
    assert.equal(readFileSync(join(root,'public/tn-carousel-contract.json'),'utf8'),'fixture');
    assert.equal(readFileSync(join(root,'src/cinematic-motion.js'),'utf8'),'trusted');
  }finally{rmSync(base,{recursive:true,force:true})}
});
