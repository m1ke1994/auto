import assert from 'node:assert/strict'
import { cleanDraft, saveDraft, loadDraft, clearDraft, recordUndo, moveHistory } from '../src/studio/editorDraft.js'
const store = new Map()
const storage = { getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k) }
const project = '11111111-1111-4111-8111-111111111111'
const other = '22222222-2222-4222-8222-222222222222'
const id = 'a'.repeat(32)
const catalog = {expected_version:'v1',source_fingerprint:'f1',fields:[{id,text:'Original',styles:{}}],color_properties:['color'],style_choices:{'font-size':['2rem']}}
const changes = {[id]:{text:'Changed',styles:{color:'#123abc'}}}
assert.equal(saveDraft(storage,project,catalog,changes),true)
assert.deepEqual(loadDraft(storage,project,catalog),changes)
assert.deepEqual(loadDraft(storage,other,catalog),{})
assert.deepEqual(loadDraft(storage,project,{...catalog,expected_version:'v2'}),{})
assert.deepEqual(loadDraft(storage,project,{...catalog,source_fingerprint:'f2'}),{})
assert.deepEqual(cleanDraft(catalog,{[id]:{text:'Original',styles:{color:'url(evil)'}},bad:{text:'unknown'}}),{})
assert.equal(clearDraft(storage,project,'v2'),true)
assert.deepEqual(loadDraft(storage,project,catalog),changes)
assert.equal(clearDraft(storage,project,'v1'),true)
assert.deepEqual(loadDraft(storage,project,catalog),{})
const undo=recordUndo([], {})
const backward=moveHistory(undo,[],changes)
assert.deepEqual(backward.draft,{})
assert.deepEqual(moveHistory(backward.to,backward.from,backward.draft).draft,changes)
assert.equal(recordUndo(Array.from({length:40},()=>({})),changes).length,30)
assert.equal(saveDraft({setItem(){throw Error('disabled')}},project,catalog,changes),false)
console.log('STUDIO_EDITOR_DRAFT_TESTS_OK')
