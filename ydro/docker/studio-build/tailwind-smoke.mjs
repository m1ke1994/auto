// Runtime-promotion smoke test: use actual compiler stylesheet and components,
// compile two real Vue entrypoints with the exact installed Vite/Tailwind.
import {mkdir,copyFile,writeFile,readFile,readdir,symlink,cp} from 'node:fs/promises';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
const root='/work';
await mkdir(join(root,'src/components'),{recursive:true});
await symlink('/opt/studio/node_modules',join(root,'node_modules'),'dir');
for(const name of ['TnContainer.vue','TnGrid.vue','TnDisclosure.vue'])
  await copyFile('/runtime/'+name,join(root,'src/components',name));
await copyFile('/runtime/tn-tailwind.css',join(root,'src/tn-tailwind.css'));
await writeFile(join(root,'package.json'),'{"type":"module","private":true}');
await writeFile(join(root,'vite.config.js'),"import {defineConfig} from 'vite';\nimport vue from '@vitejs/plugin-vue';\nimport tailwindcss from '@tailwindcss/vite';\nexport default defineConfig({plugins:[vue(),tailwindcss()],base:'./',build:{rollupOptions:{input:['index.html','secondary.html']}}});");
await writeFile(join(root,'src/App.vue'),'<script setup>\nimport TnContainer from "./components/TnContainer.vue";\nimport TnGrid from "./components/TnGrid.vue";\nimport TnDisclosure from "./components/TnDisclosure.vue";\n</script><template><main><TnContainer><TnGrid :columns="3"><article class="rounded-xl p-6 text-orange-600">One</article><article>Two</article></TnGrid><TnDisclosure label="Details" close-outside><a href="./secondary.html" class="underline">More</a></TnDisclosure></TnContainer></main></template>');
await writeFile(join(root,'src/Secondary.vue'),'<template><main class="grid grid-cols-1 md:grid-cols-2 gap-7"><h1>Secondary</h1></main></template>');
for(const [file,component,html] of [['main','App','index'],['secondary','Secondary','secondary']]){
  await writeFile(join(root,'src',file+'.js'),"import './tn-tailwind.css';import {createApp} from 'vue';import App from './"+component+".vue';createApp(App).mount('#app');");
  await writeFile(join(root,html+'.html'),'<html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module" src="/src/'+file+'.js"></script></body></html>');
}
const built=spawnSync('/opt/studio/node_modules/.bin/vite',['build','--configLoader','runner','--outDir','/work/dist'],{cwd:root,stdio:'inherit'});
assert.equal(built.status,0,'offline Tailwind build failed');
const cssFiles=(await readdir('/work/dist/assets')).filter(p=>p.endsWith('.css'));
const css=(await Promise.all(cssFiles.map(p=>readFile('/work/dist/assets/'+p,'utf8')))).join('\n');
for(const token of ['.grid-cols-1','.md\\:grid-cols-2','.lg\\:grid-cols-3','.gap-7','.rounded-xl','.text-orange-600']){
  assert.ok(css.includes(token),'Missing emitted utility '+token);
}
assert.ok(!css.includes('::backdrop{box-sizing:border-box'),'Unexpected Preflight reset');
for(const file of ['index.html','secondary.html'])assert.ok((await readFile('/work/dist/'+file,'utf8')).includes('assets/'));
await cp('/work/dist','/output',{recursive:true});
console.log('STUDIO_TAILWIND_BUILD_OK: two Vue pages, literal responsive classes and trusted components');
