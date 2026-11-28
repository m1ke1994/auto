import {test} from 'node:test';
import assert from 'node:assert/strict';
import {validatePageContract,localLink} from './multipage.mjs';
const plan={version:1,pages:[{slug:'home',title:'Главная',file:'index.html'},{slug:'teachers',title:'Teachers',file:'teachers.html'}]};
test('reject invalid and duplicate manifest paths',()=>{
  assert.equal(validatePageContract(plan).length,2);
  for(const file of ['../teachers.html','/teachers.html','teachers.html?x=1'])assert.throws(()=>validatePageContract({...plan,pages:[plan.pages[0],{...plan.pages[1],file}]}));
  assert.throws(()=>validatePageContract({...plan,pages:[...plan.pages,plan.pages[1]]}));
});
test('resolve relative links under preview UUID, reject escaping the site',()=>{
  const root='http://studio.invalid/preview/id/';
  assert.deepEqual(localLink('./index.html#home',root+'teachers.html',root),{file:'index.html',fragment:'home',raw:'./index.html#home'});
  assert.equal(localLink('/index.html',root+'teachers.html',root).invalid,true);
  assert.equal(localLink('javascript:alert(1)',root+'teachers.html',root).invalid,true);
  assert.equal(localLink('https://external.example/',root,root),null);
});
