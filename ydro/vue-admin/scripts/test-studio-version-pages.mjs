import assert from 'node:assert/strict'
import { versionPlan, previewPageList, safePreviewPage, pagePlanDiff } from '../src/studio/versionPages.js'

const home = {slug:'home',title:'Главная'}
const rooms = {slug:'rooms',title:'Номера'}
const spa = {slug:'spa',title:'СПА'}
const active = [rooms,spa]
const earlier = {pages:[]}
const candidate = {pages:[{slug:'rooms',title:'Размещение'},{slug:'restaurant',title:'Ресторан'}]}
assert.deepEqual(versionPlan(null,active),active)
assert.deepEqual(versionPlan({},active),active)
assert.deepEqual(versionPlan({pages:null},active),[])
assert.deepEqual(previewPageList(active,earlier,null,'candidate'),[home])
assert.deepEqual(previewPageList(active,earlier,candidate,'original'),[home,...active])
assert.deepEqual(previewPageList(active,earlier,candidate,'candidate'),[home,...candidate.pages])
assert.equal(safePreviewPage([home,...active],'spa'),'spa')
assert.equal(safePreviewPage([home],'spa'),'home')
assert.equal(pagePlanDiff(active,null),null)
assert.deepEqual(pagePlanDiff(active,candidate.pages),{
  added:[candidate.pages[1]],removed:[spa],renamed:[{slug:'rooms',before:'Номера',after:'Размещение'}]
})
assert.deepEqual(pagePlanDiff(active,active),{added:[],removed:[],renamed:[]})
console.log('STUDIO_VERSION_PAGE_TESTS_OK')
