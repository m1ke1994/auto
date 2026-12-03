// Candidate archives are exported by Studio. Extract only bounded, validated
// local files into the disposable Linux build workspace, never on Windows.
import { readFileSync, writeFileSync, mkdirSync, statSync, copyFileSync } from 'node:fs';
import { join, dirname, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { unzipSync } from '/opt/studio/node_modules/three/examples/jsm/libs/fflate.module.js';

const MAX_ARCHIVE=32*1024*1024, MAX_TOTAL=40*1024*1024, MAX_FILES=180;
const required=['index.html','package.json','vite.config.js','src/App.vue','src/main.js','src/components/CinemaModel.vue','src/cinematic-motion.js','public/tn-carousel-contract.json','MODEL_CREDITS.json'];
export function candidateFiles(bytes){
  if(bytes.length<22 || bytes.length>MAX_ARCHIVE) throw Error('Candidate ZIP size outside limits');
  const seen=new Set(), sizes=new Map();
  let total=0;
  const files=unzipSync(bytes,{filter({name,size,originalSize,compression}){
    if(typeof name!=='string'||name.length>450||!name.split('/').every(p=>/^[A-Za-z0-9_][A-Za-z0-9_.-]*$/.test(p))||name.split('/').some(p=>['__proto__','constructor','prototype'].includes(p))) throw Error('Unsafe candidate ZIP member');
    const key=name.toLowerCase();
    if(seen.has(key)||seen.size>=MAX_FILES) throw Error('Duplicate or excessive candidate ZIP members');
    if(!Number.isSafeInteger(size)||size<0||size>bytes.length||!Number.isSafeInteger(originalSize)||originalSize<0||![0,8].includes(compression)) throw Error('Invalid candidate ZIP member size or compression');
    total+=originalSize;
    if(total>MAX_TOTAL) throw Error('Candidate ZIP expanded size outside limits');
    seen.add(key);sizes.set(name,originalSize);
    return true;
  }});
  const names=Object.keys(files);
  if(names.length!==seen.size||names.some(n=>files[n].length!==sizes.get(n))) throw Error('Incomplete candidate ZIP extraction');
  for(const name of names){
    const parts=name.split('/');
    for(let i=1;i<parts.length;i++){
      if(seen.has(parts.slice(0,i).join('/').toLowerCase())) throw Error('Candidate ZIP file/directory collision');
    }
  }
  for(const name of required) if(!Object.hasOwn(files,name)||!files[name].length) throw Error('Candidate ZIP missing '+name);
  if(!names.some(n=>/^public\/tn-models\/[A-Za-z0-9_-]+\/model\.gltf$/.test(n))) throw Error('Candidate ZIP missing model geometry');
  return files;
}
export function prepareCandidate(archive,root,runtime){
  if(statSync(archive).size>MAX_ARCHIVE) throw Error('Candidate ZIP size outside limits');
  const files=candidateFiles(readFileSync(archive));
  for(const [name,bytes] of Object.entries(files)){
    const target=join(root,name);
    mkdirSync(dirname(target),{recursive:true});
    writeFileSync(target,bytes,{flag:'wx'});
  }
  // A resumed archive uses the current trusted renderer and matching motion code.
  copyFileSync(join(runtime,'CinemaModel.vue'),join(root,'src/components/CinemaModel.vue'));
  copyFileSync(join(runtime,'cinematic-motion.js'),join(root,'src/cinematic-motion.js'));
  console.log('ASSET_ARCHIVE_READY: '+Object.keys(files).length+' files (Linux workspace)');
}
if(process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
  try{prepareCandidate('/candidate.zip','/work','/runtime');}
  catch(error){console.error('ASSET_ARCHIVE_REJECTED: '+String(error.message).slice(0,200));process.exitCode=1;}
}
