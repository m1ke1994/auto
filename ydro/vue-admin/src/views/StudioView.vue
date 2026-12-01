<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import http from '../api/http'
import { BACKEND_URL } from '../config/env'
import { previewPageList, safePreviewPage, pagePlanDiff } from '../studio/versionPages.js'
import { cleanDraft, saveDraft, loadDraft, clearDraft, recordUndo, moveHistory, hasDraft } from '../studio/editorDraft.js'

const projects=ref([]), current=ref(null), name=ref(''), prompt=ref(''), instruction=ref(''), selected=ref(null), busy=ref(false), error=ref(''), device=ref('100%')
const deletedProjectIds=ref(new Set())
const publicContacts=ref({phone:'',email:'',address:'',yandex_map:''})
const engine=ref('cinematic'), style=ref('auto'), assetStyle=ref('realistic'), heroMode=ref('auto'), requireModel=ref(false)
const siteKind=ref('landing'), pagePlan=ref([]), previewPage=ref('home')
// New structures are planned from the description by the backend planner.
const multiUnavailable=computed(()=>config.value.worker?.required&&!config.value.worker?.multipage_available)
/* legacy manual page-plan validation retained only for old edit state; new creation is planner-driven
const pagePlanError=computed(()=>{
  if(engine.value!=='cinematic'||siteKind.value!=='multipage')return ''
  const rows=pagePlan.value
  if(rows.length<1||rows.length>5)return 'Добавьте от одной до пяти страниц.'
  if(rows.some(p=>!p.title.trim()||p.title.trim().length<2||p.title.trim().toLowerCase()==='главная'||/[<>{}]/.test(p.title)||! /^[a-z][a-z0-9-]{0,31}$/.test(p.slug)||['index','home','assets','api','admin','tn-pages-contract'].includes(p.slug)))return 'Укажите названия и уникальные адреса латиницей (например, teachers).'
  if(new Set(rows.map(p=>p.slug)).size!==rows.length||new Set(rows.map(p=>p.title.trim().toLowerCase())).size!==rows.length)return 'Названия и адреса страниц не должны повторяться.'
  return ''
})
})
*/
const pagePlanError=computed(()=> '')
const previewPages=computed(()=>previewPageList(current.value?.pages,historicalVersion.value,candidateReady.value?blockEdit.value:null,compareVersion.value))
const effectivePreviewPage=computed(()=>safePreviewPage(previewPages.value,previewPage.value))
function chooseKind(kind){
  siteKind.value=kind
  return
  if(kind==='multipage'&&!pagePlan.value.length)pagePlan.value=[{slug:'about-us',title:'О компании'},{slug:'services-list',title:'Услуги'},{slug:'contact-us',title:'Контакты'}]
}
const base='/api/studio/projects/'
const config=ref({provider:null,configured:false,cinematic_enabled:false,cinematic_max_cost_usd:2.5,worker:null})
const workerUnavailable=computed(()=>config.value.worker?.required&&!config.value.worker?.available)
const visualWorkerUnavailable=computed(()=>config.value.worker?.required&&(!config.value.worker?.visual_available||(visualChanges.value.some(c=>c.styles!==undefined)&&!config.value.worker?.visual_style_available)))
const styles=[['auto','Автоматический'],['business','Современный'],['cinema','Кинематографический']]
const heroModes=[['auto','Автовыбор композиции'],['immersive','Крупный объект на фоне'],['product','Предметная сцена'],['split','Разделённый Hero'],['cinematic','Полноэкранная сцена'],['editorial','Editorial-фотография'],['environment','Иммерсивное пространство']]
const revision=computed(()=>current.value?.revisions?.find(r=>r.id===selected.value))
const previewHtml=computed(()=>revision.value?.html.replaceAll('href="#page-', 'href="about:srcdoc#page-') || '')
const blockCatalog=ref(null),blockCatalogError=ref('')
const blockOptions=computed(()=>blockCatalog.value?.blocks?.map(b=>[b.id,b.label,b.page||'home'])||[])
const editorPageBlocks=computed(()=>blockOptions.value.filter(b=>b[2]===previewPage.value||b[2]==='shared'))
const scopeWorkerUnavailable=computed(()=>config.value.worker?.required&&!config.value.worker?.scope_edit_available)
const blockAvailable=computed(()=>blockCatalog.value?.expected_version===activeVersion.value?.id&&blockOptions.value.some(b=>b[0]===targetBlock.value))
const inspectorTab=ref('edit'), expandedPreview=ref(false)
const visualCatalog=ref(null), visualDraft=ref({}), visualSelected=ref(''), visualNote=ref(''), visualFilter=ref(''), visualFrame=ref(null)
const visualUndo=ref([]), visualRedo=ref([]), draftStored=ref(true)
const structureForm=ref({section_id:'',title:'',body:''})
const structureCatalog=computed(()=>visualCatalog.value?.structure||null)
const mediaSelected=ref(''),mediaAlt=ref(''),mediaData=ref(''),mediaPreview=ref(''),mediaProcessing=ref(false),mediaError=ref('')
let mediaReadToken=0
const mediaFields=computed(()=> (visualCatalog.value?.images||[]).filter(f=>!current.value?.pages?.length||!f.page||f.page==='shared'||f.page===previewPage.value))
const mediaField=computed(()=>mediaFields.value.find(f=>f.id===mediaSelected.value))
const visualFields=computed(()=>visualCatalog.value?.fields||[])
const visibleVisualFields=computed(()=>visualFields.value.filter(f=>!current.value?.pages?.length||!f.page||f.page==='shared'||f.page===previewPage.value))
const filteredVisualFields=computed(()=>visibleVisualFields.value.filter(f=>!visualFilter.value||f.text.toLowerCase().includes(visualFilter.value.toLowerCase())))
const visualField=computed(()=>visualFields.value.find(f=>f.id===visualSelected.value))
const visualChanges=computed(()=>visualFields.value.flatMap(f=>{
  const d=visualDraft.value[f.id];if(!d)return []
  const text=d.text??f.text, styles=d.styles
  const sorted=o=>JSON.stringify(Object.entries(o||{}).sort(([a],[b])=>a.localeCompare(b)))
  const changedStyle=styles!==undefined&&sorted(styles)!==sorted(f.styles)
  return text!==f.text||changedStyle?[{id:f.id,text,...(changedStyle?{styles}:{})}]:[]
}))
const styleLabels={'color':'Цвет текста','background-color':'Цвет фона','font-size':'Размер шрифта','font-weight':'Насыщенность','text-align':'Выравнивание','letter-spacing':'Межбуквенный интервал','padding-block':'Вертикальный отступ','padding-inline':'Горизонтальный отступ'}
const styleValueLabels={left:'Слева',center:'По центру',right:'Справа',normal:'Обычный'}
const currentVisualStyles=computed(()=>visualDraft.value[visualSelected.value]?.styles??visualField.value?.styles??{})
const visualMode=computed(()=>inspectorTab.value==='visual'&&!!visualCatalog.value&&!editingBlock.value&&!candidateReady.value)
const historyPreview=ref(null)
const historyCompare=ref(false)
const activeVersion=computed(()=>current.value?.versions?.find(v=>v.current))
const historicalVersion=computed(()=>inspectorTab.value==='versions'&&!candidateReady.value&&!editingBlock.value?current.value?.versions?.find(v=>v.id===historyPreview.value):null)
const versionLabels={initial:'Первая версия',baseline:'Сохранённая версия',accepted:'Принятое изменение',restored:'Восстановление'}
const targetBlock=ref('home'), blockInstruction=ref(''), upgradeMotion=ref(false), compareVersion=ref('candidate')
const blockEdit=computed(()=>current.value?.block_edit)
const editingBlock=computed(()=>['queued','running'].includes(blockEdit.value?.status))
const candidateReady=computed(()=>blockEdit.value?.status==='complete'&&blockEdit.value?.decision==='pending')
const blockPhaseNames={queued:'В очереди',preparing:'Подготовка',read_job:'Проверка задания',read_archive:'Чтение исходного сайта',generating:'Подготовка новой версии блока',ai_request:'ИИ редактирует выбранный блок',decode_response:'Получение ответа ИИ',decode_patch:'Обработка изменений',validate_patch:'Проверка безопасности изменений',write_archive:'Сохранение новой версии',building:'Сборка новой версии',auditing:'Проверка сайта',finalizing:'Сохранение результата'}
const blockStages=['queued','preparing','read_job','read_archive','generating','ai_request','decode_response','decode_patch','validate_patch','write_archive','building','auditing','finalizing']
const blockStep=computed(()=>Math.max(0,blockStages.indexOf(blockEdit.value?.stage)))
const blockProgress=computed(()=>blockEdit.value?.status==='complete'?100:Math.min(96,Math.round((blockStep.value/(blockStages.length-1))*100)))
const blockEventAge=computed(()=>formatDuration(now.value-Date.parse(blockEdit.value?.updated_at||blockEdit.value?.created_at||'')))
const blockEventStale=computed(()=>!!blockEdit.value?.updated_at&&now.value-Date.parse(blockEdit.value.updated_at)>180000)
const previewSrc=computed(()=>{
  const path=candidateReady.value&&compareVersion.value==='candidate'?blockEdit.value.preview_path:historicalVersion.value?historicalVersion.value.preview_path:current.value?.preview_path
  if(!path)return ''
  const file=effectivePreviewPage.value==='home'?'':effectivePreviewPage.value+'.html'
  return BACKEND_URL+path+file+(visualMode.value?'?tn_edit=1':'')
})
const previewKey=computed(()=>previewSrc.value+'|'+(current.value?.preview_version||''))
const comparisonPageMissing=computed(()=>historyCompare.value&&!!historicalVersion.value&&effectivePreviewPage.value!=='home'&&!(current.value?.pages||[]).some(p=>p.slug===effectivePreviewPage.value))
const compareCurrentSrc=computed(()=>historyCompare.value&&historicalVersion.value&&current.value?.preview_path&&!comparisonPageMissing.value?BACKEND_URL+current.value.preview_path+(effectivePreviewPage.value==='home'?'':effectivePreviewPage.value+'.html'):'')
const historicalPageDiff=computed(()=>historicalVersion.value?pagePlanDiff(current.value?.pages,historicalVersion.value.pages):null)
const candidatePageDiff=computed(()=>candidateReady.value?pagePlanDiff(current.value?.pages,blockEdit.value?.pages):null)
function pageDiffText(diff){
  if(!diff)return 'Состав страниц не подтверждён'
  const parts=[]
  if(diff.added.length)parts.push('Добавлены: '+diff.added.map(p=>p.title).join(', '))
  if(diff.removed.length)parts.push('Отсутствуют: '+diff.removed.map(p=>p.title).join(', '))
  if(diff.renamed.length)parts.push('Переименованы: '+diff.renamed.map(p=>p.before+' → '+p.after).join(', '))
  return parts.join(' · ')||'Состав страниц совпадает'
}
watch(effectivePreviewPage,slug=>{
  if(previewPage.value!==slug){
    previewPage.value=slug;visualSelected.value='';visualFilter.value='';visualNote.value='';resetMedia()
  }
})
function restoreVersion(v){
  if(!activeVersion.value||v.current||!v.restorable||activeJob.value||candidateReady.value||blockIfVisualDraft())return
  if(!window.confirm('Восстановить версию '+v.number+'? Текущая версия останется в истории.'))return
  run(async()=>{
    const id=current.value.id, version=activeVersion.value.id
    const restored=(await http.post(base+id+'/versions/'+v.id+'/restore/',{expected_version:version})).data
    const storage=browserDraftStorage();if(storage)clearDraft(storage,id,version)
    apply(restored)
    resetVisual();historyPreview.value=null;await refresh()
  })
}
function resetMedia(){
  mediaReadToken++;mediaSelected.value='';mediaAlt.value='';mediaData.value='';mediaProcessing.value=false;mediaError.value=''
  if(mediaPreview.value)URL.revokeObjectURL(mediaPreview.value)
  mediaPreview.value=''
}
function resetVisual(){
  resetMedia();structureForm.value={section_id:'',title:'',body:''}
  visualCatalog.value=null;visualDraft.value={};visualSelected.value='';visualNote.value='';visualFilter.value='';visualUndo.value=[];visualRedo.value=[];draftStored.value=true
}
function browserDraftStorage(){try{return window.sessionStorage}catch{return null}}
function pendingVisualDraft(){const storage=browserDraftStorage();return !!visualChanges.value.length||!!(storage&&hasDraft(storage,current.value?.id,activeVersion.value?.id))}
function blockIfVisualDraft(){if(!pendingVisualDraft())return false;error.value='Сначала соберите или сбросьте черновик визуального редактора.';return true}
function persistVisualDraft(){
  const storage=browserDraftStorage()
  draftStored.value=!!storage&&saveDraft(storage,current.value?.id,visualCatalog.value,visualDraft.value)
}
function setVisualDraft(next){
  const normalized=cleanDraft(visualCatalog.value,next)
  if(JSON.stringify(normalized)===JSON.stringify(visualDraft.value))return
  visualUndo.value=recordUndo(visualUndo.value,visualDraft.value);visualRedo.value=[]
  visualDraft.value=normalized;persistVisualDraft();sendVisualDraft()
}
function undoVisual(){
  const step=moveHistory(visualUndo.value,visualRedo.value,visualDraft.value);if(!step)return
  visualUndo.value=step.from;visualRedo.value=step.to;visualDraft.value=step.draft;persistVisualDraft();sendVisualDraft()
}
function redoVisual(){
  const step=moveHistory(visualRedo.value,visualUndo.value,visualDraft.value);if(!step)return
  visualRedo.value=step.from;visualUndo.value=step.to;visualDraft.value=step.draft;persistVisualDraft();sendVisualDraft()
}
function openVisual(tab='visual'){
  if(visualCatalog.value&&activeVersion.value&&visualCatalog.value.expected_version===activeVersion.value.id){inspectorTab.value=tab;historyPreview.value=null;historyCompare.value=false;return}
  run(async()=>{
    resetVisual();historyPreview.value=null;historyCompare.value=false
    const id=current.value.id, version=activeVersion.value?.id
    const catalog=(await http.get(base+id+'/visual-fields/')).data
    if(current.value?.id!==id||activeVersion.value?.id!==version||catalog.expected_version!==version)return
    visualCatalog.value=catalog
    const storage=browserDraftStorage();draftStored.value=!!storage
    visualDraft.value=storage?loadDraft(storage,id,catalog):{}
    if(Object.keys(visualDraft.value).length)visualNote.value='Черновик восстановлен для текущей версии.'
    inspectorTab.value=tab
  })
}
function sendVisualDraft(){
  if(!visualMode.value||!visualFrame.value?.contentWindow)return
  // Vue refs contain Proxy objects. Structured clone (postMessage) rejects
  // proxies even when the enclosing object/array is plain. Send only DTOs.
  try{
    const origin=new URL(previewSrc.value,window.location.href).origin
    const changes=visualChanges.value.flatMap(c=>{
      const f=visualFields.value.find(f=>f.id===c.id)
      if(!f||!visibleVisualFields.value.some(x=>x.id===f.id))return []
      const message={before:f.text,after:c.text,tag:f.tag}
      if(c.styles!==undefined){
        message.styles=Object.fromEntries(Object.entries(c.styles).filter(([,v])=>typeof v==='string'))
        message.removedStyles=Object.keys(f.styles||{}).filter(k=>!Object.hasOwn(message.styles,k))
      }
      return [message]
    })
    visualFrame.value.contentWindow.postMessage({type:'tn-visual-draft',changes},origin)
  }catch(e){
    // A preview transport failure must not unmount Studio or lose the draft.
    console.warn('Studio preview message failed:',e?.name||'Error')
    visualNote.value='Не удалось обновить предпросмотр. Черновик сохранён; можно повторить изменение или собрать версию.'
  }
}
function receiveVisual(e){
  if(!visualMode.value||e.source!==visualFrame.value?.contentWindow||e.origin!==new URL(previewSrc.value,window.location.href).origin)return
  if(e.data?.type==='tn-visual-ready'){sendVisualDraft();return}
  if(e.data?.type==='tn-visual-page-link'){visualNote.value='Переключите страницу в панели над предпросмотром. Черновик сохранится.';return}
  if(e.data?.type==='tn-visual-applied'){
    visualNote.value=e.data.applied===visualChanges.value.filter(c=>visibleVisualFields.value.some(f=>f.id===c.id)).length?'':'Некоторые тексты нельзя однозначно показать до сборки. Изменения сохранены в черновике.'
    return
  }
  if(e.data?.type!=='tn-visual-select')return
  const matches=visibleVisualFields.value.filter(f=>f.text===e.data.text&&f.tag===e.data.tag)
  if(matches.length===1){visualSelected.value=matches[0].id;visualFilter.value='';visualNote.value=''}
  else{visualNote.value='Этот элемент динамический или неоднозначный. Выберите доступный текст из списка.'}
}
function setVisualText(value){
  if(!visualField.value)return
  if(!Object.hasOwn(visualDraft.value,visualField.value.id)&&visualChanges.value.length>=12){visualNote.value='За один раз можно изменить до 12 полей.';return}
  setVisualDraft({...visualDraft.value,[visualField.value.id]:{...visualDraft.value[visualField.value.id],text:value}})
}
function setVisualStyle(key,value){
  const field=visualField.value
  if(!field||field.styles===null)return
  if(!Object.hasOwn(visualDraft.value,field.id)&&visualChanges.value.length>=12){visualNote.value='За один раз можно изменить до 12 полей.';return}
  const styles={...currentVisualStyles.value}
  if(value)styles[key]=value;else delete styles[key]
  setVisualDraft({...visualDraft.value,[field.id]:{...visualDraft.value[field.id],styles}})
}
function chooseMedia(id){
  resetMedia();mediaSelected.value=id;mediaAlt.value=mediaField.value?.alt||''
}
function blobAsBase64(blob){
  return new Promise((resolve,reject)=>{
    const reader=new FileReader()
    reader.onerror=()=>reject(new Error('Не удалось прочитать изображение.'))
    reader.onload=()=>resolve(String(reader.result).split(',')[1]||'')
    reader.readAsDataURL(blob)
  })
}
async function prepareMedia(event){
  const file=event.target.files?.[0];event.target.value=''
  if(!file||!mediaField.value)return
  const token=++mediaReadToken
  mediaProcessing.value=true;mediaError.value='';mediaData.value=''
  if(mediaPreview.value)URL.revokeObjectURL(mediaPreview.value)
  mediaPreview.value=''
  let bitmap
  try{
    if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>12*1024*1024)throw Error('Выберите JPEG, PNG или WebP до 12 МБ.')
    if(file.size<=900000&&typeof createImageBitmap!=='function'){
      // Older browsers can send a small file directly for server validation.
      const data=await blobAsBase64(file)
      if(token!==mediaReadToken)return
      mediaData.value=data;mediaPreview.value=URL.createObjectURL(file);return
    }
    bitmap=await createImageBitmap(file)
    if(file.size<=900000&&bitmap.width*bitmap.height<=12000000&&Math.max(bitmap.width,bitmap.height)<=4096){
      const data=await blobAsBase64(file);if(token!==mediaReadToken)return
      mediaData.value=data;mediaPreview.value=URL.createObjectURL(file);return
    }
    if(bitmap.width*bitmap.height>30000000||Math.max(bitmap.width,bitmap.height)>10000)throw Error('Слишком большое разрешение изображения.')
    const ratio=Math.min(1,1920/Math.max(bitmap.width,bitmap.height))
    const canvas=document.createElement('canvas');canvas.width=Math.max(16,Math.round(bitmap.width*ratio));canvas.height=Math.max(16,Math.round(bitmap.height*ratio))
    const ctx=canvas.getContext('2d');if(!ctx)throw Error('Не удалось обработать изображение.')
    ctx.drawImage(bitmap,0,0,canvas.width,canvas.height)
    let blob
    for(const quality of [.84,.72,.6]){
      blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/webp',quality))
      if(blob&&blob.size<=900000)break
    }
    if(!blob||blob.size>900000)throw Error('Не удалось уменьшить изображение до 900 КБ.')
    const data=await blobAsBase64(blob)
    if(token!==mediaReadToken)return
    mediaData.value=data;mediaPreview.value=URL.createObjectURL(blob)
  }catch(e){if(token===mediaReadToken)mediaError.value=e?.message||'Не удалось обработать изображение.'}
  finally{bitmap?.close();if(token===mediaReadToken)mediaProcessing.value=false}
}
function saveMedia(){
  if(!mediaField.value||!mediaData.value||mediaProcessing.value||mediaAlt.value.trim().length<2||activeJob.value||editingBlock.value||candidateReady.value||visualWorkerUnavailable.value||blockIfVisualDraft())return
  run(async()=>{
    const data=await http.post(base+current.value.id+'/visual-save/',{
      expected_version:visualCatalog.value.expected_version,source_fingerprint:visualCatalog.value.source_fingerprint,
      changes:[{id:mediaField.value.id,text:mediaAlt.value.trim(),image_b64:mediaData.value}]
    })
    apply(data.data);inspectorTab.value='edit';compareVersion.value='candidate';await refresh()
  })
}
function openPages(){
  inspectorTab.value='pages'
  if(current.value?.source_archive_available)openVisual('pages')
}
function saveStructure(action,sectionId){
  if(busy.value||activeJob.value||editingBlock.value||candidateReady.value||visualWorkerUnavailable.value||!structureCatalog.value||previewPage.value!=='home'||blockIfVisualDraft())return
  const operation=action==='add'?{action,...structureForm.value}:{action,section_id:sectionId}
  if(action==='delete'&&!window.confirm('Удалить раздел '+sectionId+' из новой версии? Действующая версия сохранится.'))return
  run(async()=>{
    const result=await http.post(base+current.value.id+'/visual-save/',{
      expected_version:visualCatalog.value.expected_version,source_fingerprint:visualCatalog.value.source_fingerprint,structure:operation
    })
    apply(result.data);structureForm.value={section_id:'',title:'',body:''};inspectorTab.value='edit';compareVersion.value='candidate';await refresh()
  })
}
function saveVisual(){
  if(!visualChanges.value.length||visualChanges.value.some(c=>c.text.trim().length<2)||activeJob.value||editingBlock.value||candidateReady.value)return
  run(async()=>{
    const data=await http.post(base+current.value.id+'/visual-save/',{expected_version:visualCatalog.value.expected_version,source_fingerprint:visualCatalog.value.source_fingerprint,changes:visualChanges.value})
    // Preserve the draft until acceptance; rejection or a failed build can be edited again.
    persistVisualDraft();apply(data.data);inspectorTab.value='edit';compareVersion.value='candidate';await refresh()
  })
}
async function loadBlockCatalog(){
  const id=current.value?.id, version=activeVersion.value?.id
  if(!id||!version||current.value?.generation_status!=='complete')return
  blockCatalogError.value=''
  try{
    const data=(await http.get(base+id+'/blocks/')).data
    if(current.value?.id!==id||activeVersion.value?.id!==version)return
    blockCatalog.value=data
    if(!data.blocks?.some(b=>b.id===targetBlock.value))targetBlock.value=data.blocks?.[0]?.id||''
  }catch{
    if(current.value?.id===id){blockCatalog.value=null;blockCatalogError.value='Не удалось прочитать доступные разделы сайта.'}
  }
}
function selectEditorPage(slug){
  if(!previewPages.value.some(p=>p.slug===slug)||previewPage.value===slug)return
  if(mediaData.value&&!window.confirm('Сбросить выбранное изображение и переключить страницу?'))return
  resetMedia();previewPage.value=slug;visualSelected.value='';visualFilter.value='';visualNote.value=''
}
function editScope(id){
  const block=blockOptions.value.find(b=>b[0]===id);if(!block)return
  targetBlock.value=id;inspectorTab.value='edit';historyPreview.value=null;historyCompare.value=false
  if(block[2]!=='shared')selectEditorPage(block[2])
}
function retryInstruction(edit){
  if(!edit||edit.status!=='failed'||!blockOptions.value.some(b=>b[0]===edit.block))return
  editScope(edit.block);blockInstruction.value=edit.instruction
}
const editStatusLabel=e=>({accepted:'Принято',discarded:'Отклонено',rolled_back:'Отменено',queue_failed:'Ошибка очереди',pending:({queued:'В очереди',running:'В работе',complete:'Готов к просмотру',failed:'Ошибка'})[e.status]||'Ожидает'})[e.decision]||e.status
function submitBlock(){if(!blockAvailable.value||scopeWorkerUnavailable.value||!blockInstruction.value.trim()||activeJob.value||editingBlock.value||candidateReady.value||blockIfVisualDraft())return;run(async()=>{
  const id=current.value.id
  apply((await http.post(base+id+'/blocks/'+targetBlock.value+'/regenerate/',{expected_version:activeVersion.value.id,instruction:blockInstruction.value,upgrade_motion:targetBlock.value==='home'&&upgradeMotion.value})).data)
  compareVersion.value='candidate';blockInstruction.value='';await refresh()
})}
const emptyHeroOptions=()=>({direction:'',motion:'',speed:'',lighting:''})
const heroOptions=ref(emptyHeroOptions())
const heroCaptionInput=ref('')
const heroFields=[
  ['direction','Художественное направление',{auto:'Автоматически','large-static':'Архитектура','large-dynamic':'Транспорт','compact-product':'Продукт',organic:'Природа',abstract:'Абстракция','human-scale':'Интерьер и оборудование',universal:'Сдержанное'}],
  ['motion','Движение объекта',{directed:'По сценарию',still:'Неподвижный объект'}],
  ['speed','Скорость',{focused:'Быстрее',balanced:'Умеренная',calm:'Медленнее'}],
  ['lighting','Освещение',{auto:'Автоматически',softbox:'Мягкое',dramatic:'Контрастное'}],
]
function applyHeroFilm(){if(!blockAvailable.value||scopeWorkerUnavailable.value||blockIfVisualDraft())return;run(async()=>{
  const options=Object.fromEntries(Object.entries(heroOptions.value).filter(([,value])=>value))
  const captions=heroCaptionInput.value.split('\n').map(line=>line.trim()).filter(Boolean)
  if(captions.length>5||new Set(captions).size!==captions.length||captions.some(text=>text.length<2||text.length>145||text.includes('{'))){
    error.value='Введите до пяти разных титров, от 2 до 145 символов каждый.'
    return
  }
  if(captions.length)options.captions=captions
  apply((await http.post(base+current.value.id+'/blocks/home/regenerate/',{expected_version:activeVersion.value.id,instruction:'Cinematic Hero',local_hero_film:true,upgrade_motion:true,hero_options:options})).data)
  heroOptions.value=emptyHeroOptions()
  heroCaptionInput.value=''
  compareVersion.value='candidate';await refresh()
})}
function decideBlock(editId,action){run(async()=>{
  const id=current.value.id, version=activeVersion.value?.id
  const data=(await http.post(base+id+'/block-edits/'+editId+'/'+action+'/')).data
  if(action==='accept'||action==='rollback'){const storage=browserDraftStorage();if(storage)clearDraft(storage,id,version)}
  apply(data);if(action!=='discard'||draftStored.value)resetVisual();historyPreview.value=null;compareVersion.value='candidate';await refresh()
})}
const cinematic=computed(()=>current.value?.engine==='cinematic')
const generating=computed(()=>['queued','running'].includes(current.value?.generation_status))
const visualReview=computed(()=>current.value?.visual_review || {status:'unverified',score:null,threshold:85})
const visualLabel=computed(()=>({passed:'Технически проверен · премиальная оценка пройдена',needs_revision:'Сайт готов к просмотру · дизайн требует улучшения',unavailable:'Сайт готов к просмотру · критик недоступен',skipped:'Сайт готов к просмотру · визуальная оценка пропущена',unverified:'Сайт готов к просмотру · премиальность не подтверждена'})[visualReview.value.status])

async function run(fn){if(busy.value)return;busy.value=true;error.value='';try{await fn()}catch(e){error.value=e.response?.data?.detail||'Не удалось выполнить операцию. Проверьте локальную Studio.'}finally{busy.value=false}}
function apply(project){
  const same=current.value?.id===project.id
  const previousVersion=activeVersion.value?.id
  current.value=project
  if(!same||previousVersion!==activeVersion.value?.id){blockCatalog.value=null;loadBlockCatalog();if(same&&visualCatalog.value&&visualCatalog.value.expected_version!==activeVersion.value?.id){resetVisual();inspectorTab.value='edit'}}
  if(!same){
    historyPreview.value=null
    previewPage.value='home'
    resetVisual()
    heroOptions.value=emptyHeroOptions()
    heroCaptionInput.value=''
  }
  if(!same||!project.revisions?.some(r=>r.id===selected.value))selected.value=project.revisions?.[0]?.id||null
}

const phases=[
  ['preparing','Подготовка среды','Проверка контейнеров и инструментов'],
  ['assets','Арт-дирекция и материалы','Поиск Sketchfab, проверка моделей и ракурсов'],
  ['generating','Создание сайта','OpenHands пишет компоненты и анимации'],
  ['building','Сборка проекта','Компиляция Vue и локальных ресурсов'],
  ['auditing','Браузерная проверка','Chromium проверяет desktop и mobile'],
  ['visual-review','Визуальная оценка','Критик оценивает композицию'],
  ['finalizing','Сохранение результата','Подготовка предпросмотра и ZIP']
]
const now=ref(Date.now()), lastPoll=ref(null), pollError=ref(false), showPrompt=ref(false)
const activeJob=computed(()=>projects.value.some(p=>['queued','running'].includes(p.generation_status)||['queued','running'].includes(p.block_edit?.status)))
function projectHasActiveWork(project){return ['queued','running'].includes(project?.generation_status)||['queued','running'].includes(project?.block_edit?.status)}
const phaseIndex=computed(()=>current.value?.generation_status==='complete'?phases.length:phases.findIndex(p=>p[0]===current.value?.generation_stage))
const progressKnown=computed(()=>phaseIndex.value>=0||current.value?.generation_status==='queued')
const completedSteps=computed(()=>Math.max(0,phaseIndex.value))
const elapsed=computed(()=>formatDuration(now.value-Date.parse(current.value?.created_at||'')))
const eventAge=computed(()=>formatDuration(now.value-Date.parse(current.value?.generation_event_at||'')))
const oldEvent=computed(()=>current.value?.generation_event_at && now.value-Date.parse(current.value.generation_event_at)>180000)
const pollingLabel=computed(()=>pollError.value?'Связь с API прервана — повторяем запрос':lastPoll.value?'API обновлён '+formatDuration(now.value-lastPoll.value)+' назад':'Ожидаем первый ответ API')
function formatDuration(ms){if(!Number.isFinite(ms))return '—';const s=Math.max(0,Math.floor(ms/1000));return Math.floor(s/60)+' мин '+String(s%60).padStart(2,'0')+' сек'}
function projectStatus(p){return p.engine!=='cinematic'?'Макет':({complete:'Готов',failed:'Ошибка',queued:'В очереди',running:'В работе'})[p.generation_status]||'—'}
let polling=false,disposed=false
async function refresh(){
  if(polling||disposed)return
  polling=true
  try{
    const list=(await http.get(base)).data
    if(disposed)return
    projects.value=list.filter(project=>!deletedProjectIds.value.has(project.id))
    const id=current.value?.id
    if(id&&list.some(p=>p.id===id)){
      const detail=(await http.get(base+id+'/')).data
      if(!disposed&&current.value?.id===id)apply(detail)
    }
    lastPoll.value=Date.now();pollError.value=false
  }catch(e){pollError.value=true;throw e}
  finally{polling=false}
}
function warnUnsavedDraft(event){if(visualChanges.value.length&&!draftStored.value){event.preventDefault();event.returnValue=''}}
onMounted(()=>{window.addEventListener('beforeunload',warnUnsavedDraft);window.addEventListener('message',receiveVisual);run(async()=>{config.value=(await http.get('/api/studio/config/')).data;await refresh()})})
const poll=setInterval(()=>{if(!busy.value&&(activeJob.value||generating.value||editingBlock.value||pollError.value))refresh().catch(()=>{})},3000)
let checkingWorker=false
const workerPoll=setInterval(async()=>{if(disposed||checkingWorker)return;checkingWorker=true;try{const next=(await http.get('/api/studio/config/')).data;if(!disposed)config.value=next}catch{}finally{checkingWorker=false}},5000)
const clock=setInterval(()=>{now.value=Date.now()},1000)
onBeforeUnmount(()=>{resetMedia();window.removeEventListener('beforeunload',warnUnsavedDraft);window.removeEventListener('message',receiveVisual);disposed=true;clearInterval(poll);clearInterval(clock);clearInterval(workerPoll)})

function switchProject(event){const id=event.target.value;event.target.value=current.value?.id||'';if(id&&id!==current.value?.id)open(id)}
function deleteProject(project){
  if(!project||busy.value||projectHasActiveWork(project))return
  const isCurrent=current.value?.id===project.id
  const draftWarning=isCurrent&&visualChanges.value.length?'\nНесохранённые изменения оформления также будут потеряны.':''
  const message='Удалить проект «'+project.name+'»?\n\nБудут удалены проект, история версий и его локальные файлы. Это действие нельзя отменить.'+draftWarning
  if(!window.confirm(message))return
  run(async()=>{
    await http.delete(base+project.id+'/')
    const storage=browserDraftStorage();if(storage)clearDraft(storage,project.id)
    deletedProjectIds.value=new Set([...deletedProjectIds.value,project.id])
    projects.value=projects.value.filter(item=>item.id!==project.id)
    if(isCurrent){
      current.value=null;selected.value=null;historyPreview.value=null;historyCompare.value=false
      blockCatalog.value=null;blockCatalogError.value='';resetVisual()
      inspectorTab.value='edit';targetBlock.value='home';blockInstruction.value=''
      heroOptions.value=emptyHeroOptions();heroCaptionInput.value=''
    }
  })
}
function open(id){if(visualChanges.value.length&&id!==current.value?.id&&!draftStored.value&&!window.confirm('Хранилище недоступно. Отбросить несохранённый черновик?'))return;expandedPreview.value=false;inspectorTab.value='edit';historyPreview.value=null;showPrompt.value=false;targetBlock.value='home';blockInstruction.value='';upgradeMotion.value=false;compareVersion.value='candidate';run(async()=>apply((await http.get(base+id+'/')).data))}
function newProject(from=null){
  if(visualChanges.value.length&&!draftStored.value&&!window.confirm('Хранилище недоступно. Отбросить несохранённый черновик?'))return
  resetVisual();expandedPreview.value=false;blockCatalog.value=null;blockCatalogError.value='';inspectorTab.value='edit'
  siteKind.value=from?.site_type || (from?.pages?.length?'multipage':'landing');pagePlan.value=(from?.pages||[]).map(p=>({...p}));previewPage.value='home'
  engine.value='cinematic';style.value='auto';assetStyle.value='realistic';heroMode.value='auto';requireModel.value=false
  name.value=from?from.name+' — Cinema':''
  name.value=name.value.slice(0,120)
  prompt.value=from?.prompt||''
  publicContacts.value={phone:'',email:'',address:'',yandex_map:'',...(from?.contacts||{})}
  current.value=null;selected.value=null;error.value='';showPrompt.value=false
}
function create(){if(engine.value==='cinematic'&&activeJob.value)return;if(pagePlanError.value){error.value=pagePlanError.value;return}if(engine.value==='cinematic'&&siteKind.value==='multipage'&&multiUnavailable.value){error.value='Обновите Worker и образы генератора.';return;}run(async()=>{
  const payload={name:name.value,prompt:prompt.value,style:style.value,engine:engine.value,site_type:siteKind.value,contacts:engine.value==='cinematic'?Object.fromEntries(Object.entries(publicContacts.value).filter(([,v])=>typeof v==='string'&&v.trim()).map(([k,v])=>[k,v.trim()])):{},asset_style:assetStyle.value,hero_mode:heroMode.value,require_model:requireModel.value,pages:engine.value==='cinematic'&&siteKind.value==='multipage'?pagePlan.value.map(p=>({slug:p.slug,title:p.title.trim()})):[]}
  apply((await http.post(base,payload,{timeout:engine.value==='cinematic'?15000:105000})).data)
  showPrompt.value=false;await refresh();name.value='';prompt.value=''
})}
function edit(){run(async()=>{apply((await http.post(base+current.value.id+'/edit/',{instruction:instruction.value,revision:selected.value},{timeout:105000})).data);instruction.value=''})}
function publish(){run(async()=>{current.value=(await http.post(base+current.value.id+'/publish/'+selected.value+'/')).data})}
function download(){run(async()=>{
  const path=cinematic.value?(historicalVersion.value?base+current.value.id+'/versions/'+historicalVersion.value.id+'/export/':base+current.value.id+'/cinematic-export/'):base+current.value.id+'/export/'+selected.value+'/'
  const response=await http.get(path,{responseType:'blob'});const url=URL.createObjectURL(response.data);const a=document.createElement('a');a.href=url;a.download=cinematic.value?'tracknode-cinematic-site.zip':'tracknode-site.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
})}
function openPreview(){if(previewSrc.value)window.open(previewSrc.value.split('?')[0],'_blank','noopener,noreferrer')}
</script>

<template>
<section class="studio">
<header class="studio-head">
    <div class="studio-title"><span class="eyebrow">TRACKNODE / STUDIO</span><h1>Студия сайтов</h1></div>
    <div class="studio-head-actions">
      <span class="studio-connection" role="status"><i :class="{online:config.worker?.available&&!pollError}"></i>{{pollError?'Восстанавливаем связь':workerUnavailable?'Движок недоступен':config.worker?.available?'Движок готов':'Подключение'}}</span>
      <button class="primary compact" :disabled="busy" @click="newProject()">+ Новый проект</button>
    </div>
  </header>
  <div v-if="error" role="alert" class="notice error">{{error}}</div>
  <div v-if="workerUnavailable" role="status" class="notice error">Обработчик Studio недоступен. Новые задания временно отключены. Уже поставленные задания сохранены; проверяем восстановление.</div>
  <div v-if="current" class="project-switcher">
    <label for="studio-project-picker">Проект</label>
    <select id="studio-project-picker" :value="current.id" :disabled="busy" @change="switchProject">
      <option v-if="!projects.some(p=>p.id===current.id)" :value="current.id">{{current.name}}</option>
      <option v-for="p in projects" :key="p.id" :value="p.id">{{p.name}} · {{projectStatus(p)}}</option>
    </select>
    <button type="button" class="delete-project" :disabled="busy||projectHasActiveWork(current)" :title="projectHasActiveWork(current)?'Дождитесь завершения задания':'Удалить проект'" @click="deleteProject(current)">Удалить проект</button>
    <span v-if="activeVersion" class="current-version">Версия {{activeVersion.number}}</span>
    <span class="project-state" :class="current.generation_status">{{projectStatus(current)}}</span>
  </div>
  <div v-else class="project-strip">
    <div class="section-heading"><span>Мои проекты <small>{{projects.length}}</small></span></div>
    <div v-if="projects.length" class="projects">
      <div v-for="p in projects" :key="p.id" class="project-card">
        <button type="button" class="project-open" :disabled="busy" :class="{active:current?.id===p.id}" @click="open(p.id)">
          <span class="project-name">{{p.name}}</span><small :class="['project-state',p.generation_status]">{{projectStatus(p)}}</small>
        </button>
        <button type="button" class="project-delete" :disabled="busy||projectHasActiveWork(p)" :aria-label="'Удалить проект '+p.name" :title="projectHasActiveWork(p)?'Дождитесь завершения задания':'Удалить проект'" @click="deleteProject(p)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="m19 6-1 14H6L5 6"/><path d="M10 11v5M14 11v5"/></svg>
        </button>
      </div>
    </div>
    <p v-else class="muted">Здесь появятся созданные сайты.</p>
  </div>

  <form v-if="!current" class="panel create-form" @submit.prevent="create">
    <div class="form-heading"><span class="eyebrow">НОВЫЙ ПРОЕКТ</span><h2>Расскажите о своей идее</h2><p class="muted">Движок сам разработает композицию, подберёт материалы и создаст сайт.</p></div>
    <div class="choice-grid"><label>Тип сайта<select v-model="engine"><option value="cinematic">Полноценный сайт</option><option value="quick">Быстрый макет</option></select></label><label>Стиль<select v-model="style"><option v-for="s in styles" :key="s[0]" :value="s[0]">{{s[1]}}</option></select></label></div>
    <fieldset v-if="engine==='cinematic'" class="site-kind"><legend>Структура сайта</legend><div class="kind-choices"><button type="button" :class="{active:siteKind==='landing'}" :aria-pressed="siteKind==='landing'" @click="chooseKind('landing')"><strong>Лендинг</strong><small>Одна страница с разделами</small></button><button type="button" :class="{active:siteKind==='multipage'}" :aria-pressed="siteKind==='multipage'" @click="chooseKind('multipage')"><strong>Многостраничный сайт</strong><small>Главная и отдельные страницы</small></button></div><div v-if="siteKind==='multipage'" class="page-plan"><p class="muted">Главная добавляется автоматически. До пяти дополнительных страниц. Адреса и названия можно изменить перед генерацией.</p><div v-for="(p,i) in pagePlan" :key="i" class="page-plan-row"><label>Название страницы {{i+1}}<input v-model="p.title" maxlength="80" required placeholder="Преподаватели"></label><label>Адрес страницы {{i+1}}<input v-model.trim="p.slug" maxlength="32" required pattern="[a-z][a-z0-9-]{0,31}" placeholder="teachers"></label><button type="button" :disabled="pagePlan.length<=1" :aria-label="'Удалить страницу '+(i+1)" @click="pagePlan.splice(i,1)">×</button></div><button type="button" :disabled="pagePlan.length>=5" @click="pagePlan.push(newPage())">+ Добавить страницу</button><p v-if="pagePlanError" class="muted" role="status">{{pagePlanError}}</p><p v-if="multiUnavailable" class="notice error">Для многостраничной генерации требуется обновить Worker и образы.</p></div></fieldset>
    <label>Название<input v-model="name" required maxlength="120" placeholder="Например, NOIR CHRONOS"></label>
    <label>Описание<textarea v-model="prompt" required maxlength="8000" rows="6" placeholder="Опишите бизнес, аудиторию, дизайн, разделы и публичные контакты (если нужны)."></textarea><small class="field-count">{{prompt.length}} / 8000</small></label>
    <template v-if="engine==='cinematic'">
      <details class="advanced"><summary>Контакты и Яндекс Карты <span>Необязательно</span></summary>
        <div class="choice-grid"><label>Телефон<input v-model.trim="publicContacts.phone" maxlength="32" type="tel" placeholder="+7"></label><label>Email<input v-model.trim="publicContacts.email" maxlength="180" type="email"></label></div>
        <label>Публичный адрес офиса<input v-model.trim="publicContacts.address" maxlength="250" :required="!!publicContacts.yandex_map" placeholder="Город, улица, дом"></label>
        <label>Ссылка на виджет Яндекс Карт<input v-model.trim="publicContacts.yandex_map" type="url" maxlength="1000" placeholder="https://api-maps.yandex.ru/frame/v1/-/…"></label>
        <p class="muted">В Яндекс Картах найдите офис или поставьте метку → Поделиться → Виджет с картой → скопируйте только адрес src из iframe. Карта загружается по нажатию посетителя.</p>
      </details>
      <details class="advanced"><summary>Дополнительные настройки <span>Композиция</span></summary>
        <div class="choice-grid"><label>Первый экран<select v-model="heroMode"><option v-for="h in heroModes" :key="h[0]" :value="h[0]">{{h[1]}}</option></select></label><label>Стиль изображений<select v-model="assetStyle"><option value="realistic">Реалистичный</option><option value="stylized">Стилизованный</option></select></label></div>
        <label class="check"><input v-model="requireModel" type="checkbox"> Обязательно использовать 3D-модель.</label>
      </details>
      
      <div class="cost-note">Бюджет генерации — <strong>&#36;{{Number(config.cinematic_max_cost_usd).toFixed(2)}}</strong>. Подбор материалов и оценка дизайна оплачиваются отдельно.</div>
      <p v-if="activeJob" class="notice">У вас уже выполняется генерация. Откройте её в списке проектов.</p>
    </template>
    <p v-if="engine==='quick'" class="cost-note">Быстрый макет без фотографий и 3D.</p>
    <p v-if="engine==='cinematic'&&!config.cinematic_enabled" class="notice error">Создание полноценных сайтов временно недоступно.</p>
    <button class="primary launch" :disabled="busy||(engine==='cinematic'?(!config.cinematic_enabled||workerUnavailable||activeJob||(siteKind==='multipage'&&(multiUnavailable||!!pagePlanError))):!config.configured)">{{busy?'Отправляем запрос…':engine==='cinematic'?'Создать сайт':'Создать быструю концепцию'}}</button>
  </form>

  <div v-else class="workspace" :class="{'preview-expanded':expandedPreview}">
    <aside v-show="!expandedPreview" class="panel project-info" aria-label="Редактор сайта">
      <div class="inspector-top">
      <div class="inspector-heading"><div><span class="eyebrow">РЕДАКТОР</span><h2>{{current.name}}</h2></div><span v-if="visualMode" class="mode-label">Без ИИ</span></div>
      <div v-if="cinematic" class="inspector-tabs" aria-label="Панель проекта">
        <button type="button" :class="{active:inspectorTab==='visual'}" :aria-pressed="inspectorTab==='visual'" :disabled="busy||editingBlock||candidateReady||generating||current.generation_status!=='complete'" @click="visualCatalog?inspectorTab='visual':openVisual()">Визуально <i v-if="visualChanges.length" class="draft-dot" aria-label="Есть черновик"></i></button>
        <button type="button" :class="{active:inspectorTab==='edit'}" :aria-pressed="inspectorTab==='edit'" @click="inspectorTab='edit'">ИИ-правка</button>
        <button type="button" :class="{active:inspectorTab==='media'}" :aria-pressed="inspectorTab==='media'" :disabled="busy||editingBlock||candidateReady||generating||current.generation_status!=='complete'" @click="openVisual('media')">Медиа</button>
        <button type="button" :class="{active:inspectorTab==='pages'}" :aria-pressed="inspectorTab==='pages'" :disabled="busy||editingBlock||candidateReady||generating||current.generation_status!=='complete'" @click="openPages">Страницы</button>
        <button type="button" :class="{active:inspectorTab==='versions'}" :aria-pressed="inspectorTab==='versions'" :disabled="busy||editingBlock||candidateReady||generating" @click="inspectorTab='versions'">Версии</button>
        <button type="button" :class="{active:inspectorTab==='info'}" :aria-pressed="inspectorTab==='info'" @click="inspectorTab='info'">О проекте</button>
      </div></div>
      <div class="inspector-body">
      <p v-if="current.generation_status==='failed'" class="notice error">Не удалось создать сайт. {{current.generation_error}}</p>
      <div v-if="!cinematic||inspectorTab==='info'" class="project-details">
        <details class="brief"><summary>Описание проекта</summary><p class="project-description">{{current.prompt}}</p></details>
      </div>
      <section v-if="visualMode" class="visual-editor">
        <div class="section-heading"><strong>Текст и оформление</strong></div>
        <div class="draft-tools"><button type="button" :disabled="busy||!visualUndo.length" @click="undoVisual">Отменить</button><button type="button" :disabled="busy||!visualRedo.length" @click="redoVisual">Повторить</button></div>
        <p v-if="!draftStored&&visualChanges.length" class="notice error">Хранилище браузера недоступно. Сохраните изменения перед закрытием страницы.</p>
        <p class="editor-hint">Нажмите текст на сайте или найдите его в списке. Изменения появятся в предпросмотре.</p>
        <input v-model="visualFilter" placeholder="Поиск текста" aria-label="Поиск текста">
        <label>Элемент<select v-model="visualSelected"><option value="">Выберите текст</option><option v-for="f in filteredVisualFields" :key="f.id" :value="f.id">{{f.section}} · {{f.text.slice(0,90)}}</option></select></label>
        <p v-if="!visualFields.length" class="muted">В исходниках нет поддерживаемых статических полей.</p>
        <label v-if="visualField">Текст<textarea :value="visualDraft[visualField.id]?.text??visualField.text" maxlength="500" rows="4" @input="setVisualText($event.target.value)"></textarea></label>
        <div v-if="visualField&&visualField.styles!==null" class="visual-style-controls">
          <div class="section-heading"><span>Оформление</span></div>
          <div v-for="key in visualCatalog.color_properties" :key="key" class="visual-color">
            <label>{{styleLabels[key]}}<input type="color" :aria-label="styleLabels[key]" :value="currentVisualStyles[key]||'#ffffff'" @input="setVisualStyle(key,$event.target.value)"></label>
            <button type="button" class="text-button" :aria-label="'Сбросить '+styleLabels[key]" :disabled="!currentVisualStyles[key]" @click="setVisualStyle(key,'')">Авто</button>
          </div>
          <label v-for="(choices,key) in visualCatalog.style_choices" :key="key">{{styleLabels[key]}}<select :aria-label="styleLabels[key]" :value="currentVisualStyles[key]||''" @change="setVisualStyle(key,$event.target.value)"><option value="">Как в дизайне</option><option v-for="choice in choices" :key="choice" :value="choice">{{styleValueLabels[choice]||choice}}</option></select></label>
        </div>
        <p v-else-if="visualField" class="muted">Собственные стили элемента защищены. Можно изменить текст.</p>
        <p v-if="visualNote" class="muted" role="status">{{visualNote}}</p>
        <p v-if="visualWorkerUnavailable" class="notice error">Для сохранения необходимо обновить обработчик Studio.</p>
      </section>
      <section v-if="cinematic&&inspectorTab==='media'&&visualCatalog&&!editingBlock&&!candidateReady" class="editor-media-panel">
        <div class="section-heading"><strong>Изображения</strong><small>Без ИИ</small></div>
        <p class="editor-hint">Замените изображение в исходном сайте. Новая версия будет собрана и проверена, действующая версия останется неизменной.</p>
        <p v-if="!mediaFields.length" class="muted">На выбранной странице нет поддерживаемых статических изображений. Изображения внутри динамических галерей пока защищены.</p>
        <label v-else>Изображение<select :value="mediaSelected" :disabled="busy" @change="chooseMedia($event.target.value)"><option value="">Выберите изображение</option><option v-for="(f,i) in mediaFields" :key="f.id" :value="f.id">{{f.section}} · {{f.alt||f.source||'Фото '+(i+1)}}</option></select></label>
        <template v-if="mediaField">
          <label>Новая фотография<input type="file" accept="image/jpeg,image/png,image/webp" :disabled="busy||mediaProcessing" @change="prepareMedia"></label>
          <p v-if="mediaProcessing" role="status" class="muted">Подготовка изображения…</p>
          <img v-if="mediaPreview" :src="mediaPreview" alt="Предпросмотр выбранного изображения" class="editor-media-preview">
          <label>Описание изображения для доступности<input v-model="mediaAlt" maxlength="500" placeholder="Например, фасад загородного дома"></label>
          <p v-if="mediaError" role="alert" class="notice error">{{mediaError}}</p>
          <p v-if="visualWorkerUnavailable" class="notice error">Для сборки необходимо обновить обработчик Studio.</p>
        </template>
      </section>
      <section v-if="cinematic&&inspectorTab==='pages'&&current.generation_status==='complete'" class="editor-pages-panel">
        <div class="section-heading"><strong>Структура сайта</strong><small>{{previewPages.length}}</small></div>
        <div class="editor-page-list"><button v-for="p in previewPages" :key="p.slug" type="button" :class="{active:previewPage===p.slug}" :aria-pressed="previewPage===p.slug" @click="selectEditorPage(p.slug)"><strong>{{p.title}}</strong><small>{{p.slug==='home'?'index.html':p.slug+'.html'}}</small></button></div>
        <div class="section-heading"><strong>Разделы выбранной страницы</strong></div>
        <p v-if="blockCatalogError" role="alert" class="notice error">{{blockCatalogError}} <button type="button" @click="loadBlockCatalog">Повторить</button></p>
        <p v-else-if="!editorPageBlocks.length" class="muted">Нет доступных разделов для безопасной правки.</p>
        <div class="editor-scope-list"><button v-for="b in editorPageBlocks" :key="b[0]" type="button" @click="editScope(b[0])"><span>{{b[1]}}</span><small>{{b[2]==='shared'?'Общий блок':'ИИ-правка'}}</small></button></div>
        <button type="button" :disabled="busy" @click="visualCatalog?inspectorTab='visual':openVisual()">Редактировать текст и оформление</button>
        <section v-if="previewPage==='home'&&structureCatalog" class="editor-structure-panel">
          <div class="section-heading"><strong>Порядок и состав главной</strong><small>Без ИИ</small></div>
          <p class="editor-hint">Изменения структуры сначала собираются в отдельную версию. Обязательные и связанные разделы защищены.</p>
          <div v-for="row in structureCatalog.sections" :key="row.id" class="structure-row">
            <strong>{{blockOptions.find(b=>b[0]===row.id)?.[1]||row.id}}</strong>
            <div class="structure-actions">
              <button type="button" :disabled="busy||activeJob||visualWorkerUnavailable||!row.can_up" :aria-label="'Выше: '+row.id" @click="saveStructure('up',row.id)">↑</button>
              <button type="button" :disabled="busy||activeJob||visualWorkerUnavailable||!row.can_down" :aria-label="'Ниже: '+row.id" @click="saveStructure('down',row.id)">↓</button>
              <button v-if="row.can_delete" type="button" :disabled="busy||activeJob||visualWorkerUnavailable" :aria-label="'Удалить: '+row.id" @click="saveStructure('delete',row.id)">Удалить</button>
            </div>
          </div>
          <details v-if="structureCatalog.can_add" class="advanced">
            <summary>Добавить текстовый раздел</summary>
            <form @submit.prevent="saveStructure('add')">
              <label>Адрес раздела<input v-model.trim="structureForm.section_id" required maxlength="48" pattern="[a-z][a-z0-9-]{0,47}" placeholder="project-details"></label>
              <label>Заголовок<input v-model.trim="structureForm.title" minlength="2" maxlength="120" required></label>
              <label>Описание<textarea v-model.trim="structureForm.body" minlength="10" maxlength="1200" rows="3" required placeholder="Один абзац текста"></textarea></label>
              <button type="submit" class="primary" :disabled="busy||activeJob||visualWorkerUnavailable">Собрать версию</button>
            </form>
          </details>
        </section>
        <p class="muted">Отдельные страницы можно выбирать и редактировать. Создание и удаление HTML-страниц после генерации пока не поддерживается.</p>
      </section>
      <section v-if="cinematic&&inspectorTab==='versions'&&current.generation_status==='complete'" class="version-history">
        <div class="section-heading"><span>История версий</span><button type="button" class="text-button" @click="historyPreview=null">Текущая</button></div>
        <p v-if="!current.versions?.length" class="muted">История появится после создания сайта.</p>
        <article v-for="v in current.versions" :key="v.id" class="version-entry" :class="{active:historyPreview===v.id}">
          <div class="version-heading"><strong>Версия {{v.number}}</strong><small v-if="v.current" class="project-state complete">Текущая</small></div>
          <details v-if="Array.isArray(v.pages)" class="version-pages"><summary>Страниц: {{v.pages.length+1}} · {{v.pages.length?'Multi-page':'Landing'}}</summary><ul><li>Главная</li><li v-for="page in v.pages" :key="page.slug">{{page.title}} <small>{{page.slug}}.html</small></li></ul></details>
          <small v-else class="muted">Состав страниц версии не подтверждён</small>
          <p>{{versionLabels[v.kind]||'Сохранённая версия'}}</p>
          <small v-if="v.legacy" class="muted">Из существующей истории</small><small v-else class="muted">{{new Date(v.created_at).toLocaleString('ru-RU')}}</small>
          <p v-if="v.instruction" class="brief-text">{{v.instruction}}</p>
          <p v-if="!v.preview_path" class="muted">Сборка недоступна</p><small v-if="v.integrity==='unrecorded'" class="muted">Историческая целостность не зафиксирована</small>
          <div class="version-actions"><button :disabled="busy||!v.preview_path" @click="historyCompare=false;historyPreview=v.current?null:v.id">Посмотреть</button><button v-if="!v.current" :disabled="busy||!v.preview_path||!current.preview_path" @click="historyPreview=v.id;historyCompare=true">Сравнить</button><button v-if="!v.current" :disabled="busy||activeJob||candidateReady||!v.restorable" @click="restoreVersion(v)">Восстановить</button></div>
        </article>
      </section>
      <template v-if="!cinematic"><button class="primary" :disabled="busy" @click="newProject(current)">Создать полноценный сайт</button><h3>История изменений</h3><div class="revision-list"><button v-for="r in current.revisions" :key="r.id" :disabled="busy" :class="{active:r.id===selected}" @click="selected=r.id">{{r.instruction}}</button></div><form @submit.prevent="edit"><label>Изменение<textarea v-model="instruction" required maxlength="8000" rows="3" placeholder="Например: сделай тёмный дизайн"></textarea></label><button :disabled="busy||!config.configured||!revision">Создать версию</button></form></template>
      <div v-else-if="cinematic&&current.generation_status==='complete'" v-show="inspectorTab==='edit'||candidateReady||editingBlock" class="block-editor">
        <div class="section-heading"><span>AI-ассистент</span><small v-if="activeVersion">Версия {{activeVersion.number}}</small></div>
        <p class="editor-hint">Выберите раздел и опишите изменение обычными словами. Действующий сайт не изменится, пока вы не примете результат.</p>
        <p v-if="!current.source_archive_available" class="muted">Для правки нужен сохранённый исходный ZIP.</p>
        <template v-else>
          <p v-if="blockCatalogError" class="notice error">{{blockCatalogError}} <button type="button" @click="loadBlockCatalog">Повторить</button></p>
          <p v-else-if="!blockOptions.length&&!editingBlock&&!candidateReady" class="muted">Нет доступных однозначно определённых разделов или исходники ещё проверяются.</p>
          <p v-if="scopeWorkerUnavailable" class="notice error">Для ИИ-правок обновите обработчик Studio.</p>
          <div v-if="current.block_edits?.length" class="editor-chat" aria-label="История команд ИИ"><article v-for="e in [...current.block_edits].reverse()" :key="e.id" class="editor-chat-entry"><div class="editor-chat-request"><small>{{blockOptions.find(b=>b[0]===e.block)?.[1]||(e.block==='manual'?'Визуальная правка':e.block)}}</small><p>{{e.instruction}}</p></div><div class="editor-chat-result"><strong>{{editStatusLabel(e)}}</strong><p v-if="e.status==='failed'&&e.error">{{e.error}}</p><button v-if="e.status==='failed'&&!editingBlock&&!candidateReady&&blockOptions.some(b=>b[0]===e.block)" type="button" :disabled="busy" @click="retryInstruction(e)">Повторить команду</button></div></article></div>
          <label v-if="!editingBlock&&!candidateReady&&blockOptions.length" class="block-picker">Раздел сайта<select v-model="targetBlock" :disabled="busy" aria-label="Раздел сайта" @change="editScope(targetBlock)"><option v-for="b in blockOptions" :key="b[0]" :value="b[0]">{{b[1]}}</option></select></label>
          <form v-if="!editingBlock&&!candidateReady" id="studio-ai-edit" @submit.prevent="submitBlock">
            
            <label>Что изменить?<textarea v-model="blockInstruction" required maxlength="4000" rows="3" placeholder="Опишите, что хотите изменить…"></textarea></label>
            <details v-if="targetBlock==='home'" class="advanced editor-advanced">
              <summary>Настройки анимации</summary>
              <label v-for="[key,label,options] in heroFields" :key="key">{{ label }}
                <select v-model="heroOptions[key]" :aria-label="label"><option value="">Текущее</option><option v-for="(text,value) in options" :key="value" :value="value">{{ text }}</option></select>
              </label>
              <label>Титры, по одному на строке<textarea v-model="heroCaptionInput" rows="3" maxlength="729" placeholder="Текущие титры"></textarea></label>
              <button type="button" :disabled="busy||activeJob||scopeWorkerUnavailable||!blockAvailable||!config.cinematic_enabled" @click="applyHeroFilm">Обновить киносцену</button>
              <label class="check"><input v-model="upgradeMotion" type="checkbox"> Обновить анимацию при правке блока</label>
            </details>

          </form>
          <div v-if="editingBlock" role="status" class="notice block-live-status"><div class="block-live-heading"><strong>{{blockPhaseNames[blockEdit.stage]||'Выполняется правка'}}</strong><span>{{blockProgress}}%</span></div><div class="progress-track"><span :style="{width:blockProgress+'%'}"/></div><small>Последнее подтверждение движка: {{blockEventAge}} назад. Статус обновляется автоматически.</small><p v-if="blockEventStale" class="block-stale">Движок пока не сообщил новый этап. Проверяем выполнение — не запускайте повторную правку.</p></div>
          <div v-if="blockEdit?.status==='failed'" class="notice error">Правка не завершилась. Исходный сайт сохранён. <span v-if="blockEdit.error">{{blockEdit.error}}</span></div>
<div v-if="candidateReady" class="notice"><strong>Новый вариант собран</strong><p class="muted">Сравните результат с действующим сайтом. Изменения вступят в силу только после принятия.</p></div>
          <details v-if="current.block_edits?.length" class="block-history"><summary>Управление принятыми правками</summary><article v-for="e in current.block_edits" :key="e.id"><strong>{{blockOptions.find(b=>b[0]===e.block)?.[1]||e.block}}</strong><small>{{({pending:e.status==='failed'?'Ошибка':e.status==='complete'?'Готов к просмотру':'В работе',accepted:'Принято',discarded:'Отклонено',rolled_back:'Отменено'})[e.decision]}}</small><p class="brief-text">{{e.instruction}}</p><button v-if="e.decision==='accepted'&&current.preview_version===e.candidate_run" :disabled="busy||editingBlock||candidateReady" @click="decideBlock(e.id,'rollback')">Откатить версию</button></article></details>
        </template>
      </div>
      <div v-else-if="generating" class="muted small-info">Можно закрыть страницу — создание продолжится.</div>
      </div>
      <div v-if="candidateReady" class="inspector-footer">
        <div class="footer-caption"><strong>Проверка результата</strong><span>Не сохранено</span></div>
        <div class="decision-actions compare-actions"><button :class="{active:compareVersion==='original'}" @click="compareVersion='original'">До</button><button :class="{active:compareVersion==='candidate'}" @click="compareVersion='candidate'">После</button></div>
        <div class="decision-actions"><button :disabled="busy" @click="decideBlock(blockEdit.id,'discard')">Отклонить</button><button class="primary" :disabled="busy" @click="decideBlock(blockEdit.id,'accept')">Принять</button></div>
      </div>
      <div v-else-if="inspectorTab==='media'&&cinematic&&visualCatalog&&!editingBlock" class="inspector-footer">
        <small>Загрузка собственного фото не расходует AI-токены.</small>
        <button type="button" class="primary" :disabled="busy||activeJob||visualWorkerUnavailable||mediaProcessing||!mediaField||!mediaData||mediaAlt.trim().length<2" @click="saveMedia">Собрать версию с фото</button>
      </div>
      <div v-else-if="visualMode" class="inspector-footer">
        <div class="footer-caption" aria-live="polite"><strong>{{visualChanges.length ? 'Черновик · '+visualChanges.length+' / 12' : 'Нет изменений'}}</strong><span>Без ИИ</span></div>
        <div class="decision-actions"><button :disabled="busy||!visualChanges.length" @click="setVisualDraft({})">Сбросить</button><button class="primary" :disabled="busy||activeJob||visualWorkerUnavailable||!visualChanges.length||visualChanges.some(c=>c.text.trim().length<2)" @click="saveVisual">Собрать версию</button></div>
        <small>{{draftStored?'Черновик хранится в этой вкладке. ':''}}Действующий сайт сохранится до принятия версии.</small>
      </div>
      <div v-else-if="cinematic&&inspectorTab==='edit'&&current.generation_status==='complete'&&current.source_archive_available&&!editingBlock" class="inspector-footer">
        <small>ИИ-правка расходует токены. Отправка начинается только по вашей команде.</small>
        <button type="submit" form="studio-ai-edit" class="primary" :disabled="busy||activeJob||scopeWorkerUnavailable||!blockAvailable||!config.cinematic_enabled||!blockInstruction.trim()">Применить изменения</button>
      </div>
    </aside>
    <main class="panel preview-panel">
      <div class="toolbar"><div class="preview-title"><strong>Предпросмотр</strong><small>{{candidateReady?(compareVersion==='candidate'?'Новая версия':'Действующая версия'):visualMode?'Режим редактирования':historicalVersion?'История':'Действующий сайт'}}</small></div><div class="devices"><button :class="{active:device==='100%'}" :aria-pressed="device==='100%'" @click="device='100%'" aria-label="Компьютер" title="Компьютер"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="13" rx="2"/><path d="M12 16v5m-4 0h8"/></svg></button><button :class="{active:device==='834px'}" :aria-pressed="device==='834px'" @click="device='834px'" aria-label="Планшет" title="Планшет"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><rect x="5" y="2" width="14" height="20" rx="2"/><path d="M11 18h2"/></svg></button><button :class="{active:device==='390px'}" :aria-pressed="device==='390px'" @click="device='390px'" aria-label="Телефон" title="Телефон"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/></svg></button></div><div class="actions"><button type="button" :aria-pressed="expandedPreview" @click="expandedPreview=!expandedPreview">{{expandedPreview?'Показать редактор':'Развернуть'}}</button><button v-if="cinematic" :disabled="!previewSrc" @click="openPreview">Открыть ↗</button><button v-else :disabled="busy||!revision" @click="publish">Утвердить локально</button><button :disabled="busy||(cinematic?(!previewSrc||!(historicalVersion?historicalVersion.source_archive_available:current.source_archive_available)):!revision)" @click="download">{{candidateReady?'ZIP действующей версии':historicalVersion?'ZIP версии '+historicalVersion.number:'Скачать ZIP'}}</button></div></div>
      <div v-if="cinematic&&previewPages.length>1" class="preview-pages"><label>Страница<select :value="previewPage" aria-label="Страница предпросмотра" @change="selectEditorPage($event.target.value);$event.target.value=previewPage"><option v-for="p in previewPages" :key="p.slug" :value="p.slug">{{p.title}}</option></select></label><small>{{previewPages.length}} страниц · {{effectivePreviewPage==='home'?'index.html':effectivePreviewPage+'.html'}}</small></div>
      <div v-if="editingBlock" class="preview-job-status" role="status"><span>{{blockPhaseNames[blockEdit.stage]||'Выполняется правка'}}</span><div class="progress-track"><span :style="{width:blockProgress+'%'}"/></div><strong>{{blockProgress}}%</strong></div>
      <div v-if="historicalVersion&&!candidateReady" class="version-preview-label"><span>Предпросмотр версии {{historicalVersion.number}} · действующий сайт не изменён</span><button class="text-button" @click="historyPreview=null">Вернуться</button></div>
      <p v-if="historicalVersion&&!candidateReady" class="version-page-diff" role="status">{{pageDiffText(historicalPageDiff)}}</p>
      <p v-if="comparisonPageMissing" class="notice" role="status">Этой страницы нет в текущей версии. Показана только историческая версия.</p>
      <p v-if="candidateReady&&candidatePageDiff" class="version-page-diff">{{pageDiffText(candidatePageDiff)}}</p>
      <div v-if="cinematic&&generating" class="waiting">
        <div class="progress-head"><div><span class="eyebrow">ГЕНЕРАЦИЯ САЙТА</span><h2>{{current.generation_status==='queued'?'В очереди':phaseIndex>=0?phases[phaseIndex]?.[1]:'Создание сайта'}}</h2></div><span class="elapsed">{{elapsed}}</span></div>
        <div v-if="progressKnown" class="progress-track" role="progressbar" aria-label="Завершённые этапы" :aria-valuenow="completedSteps" aria-valuemin="0" :aria-valuemax="phases.length"><span :style="{width:(completedSteps/phases.length*100)+'%'}"/></div>
        <div v-else class="progress-track indeterminate" role="progressbar" aria-label="Выполнение без детализации"><span/></div>
        <p v-if="progressKnown" class="muted">{{completedSteps}} из {{phases.length}} этапов завершено</p>
        <ol class="phase-list"><li v-for="(phase,index) in phases" :key="phase[0]" :class="{done:phaseIndex>index,working:phaseIndex===index}"><span class="phase-dot"><template v-if="phaseIndex>index">✓</template><template v-else>{{index+1}}</template></span><div><strong>{{phase[1]}}</strong></div><span v-if="phaseIndex===index" class="phase-live">В работе</span></li></ol>
        <p v-if="pollError" role="status" class="muted">Восстанавливаем соединение…</p>
        <p v-if="oldEvent&&!pollError" class="notice">Этот этап занимает больше времени, чем обычно.</p>
      </div>
      <div v-else-if="cinematic&&previewSrc&&compareCurrentSrc" class="version-comparison"><section><small>Текущая версия</small><iframe title="Текущая версия" sandbox="allow-scripts allow-same-origin" :src="compareCurrentSrc" :style="{width:device,maxWidth:'100%'}"/></section><section><small>Версия {{historicalVersion.number}}</small><iframe title="Историческая версия" :key="previewKey" sandbox="allow-scripts allow-same-origin" :src="previewSrc" :style="{width:device,maxWidth:'100%'}"/></section></div>
      <div v-else-if="cinematic&&previewSrc" class="preview-frame"><iframe ref="visualFrame" title="Кинематографический предпросмотр сайта" @load="sendVisualDraft" :key="previewKey" sandbox="allow-scripts allow-same-origin" :src="previewSrc" :style="{width:device,maxWidth:'100%'}"/></div>
      <div v-else-if="!cinematic&&revision" class="preview-frame"><iframe title="Предпросмотр сайта" sandbox="" :srcdoc="previewHtml" :style="{width:device,maxWidth:'100%'}"/></div>
      <div v-else class="empty-preview"><h2>{{current.generation_status==='failed'?'Генерация не завершилась':'Предпросмотр недоступен'}}</h2><p class="muted">Предпросмотр появится после создания сайта.</p></div>
    </main>
  </div>
</section>
</template>

<style scoped>
.block-editor{border-top:1px solid var(--line);margin-top:16px;padding-top:16px}.block-options{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:5px;margin:12px 0}.block-options button{padding:8px;font-size:12px}.block-editor form>button{width:100%}.block-editor .decision-actions{display:grid;grid-template-columns:1fr 1fr;gap:6px}.block-history{margin-top:14px;font-size:12px}.block-history summary{cursor:pointer;color:var(--muted)}.block-history article{border-top:1px solid var(--line);padding:10px 0}.block-history small{display:block;color:var(--muted);margin-top:4px}
.studio{--line:#344153;--muted:#9baac0;--accent:#698dff;--panel:#111a28;padding:24px clamp(12px,2vw,28px);max-width:1720px;margin:auto;color:inherit;min-width:0}
.studio-head,.section-heading,.toolbar,.progress-head{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.studio-head{margin-bottom:20px}.studio h1{font-size:36px;line-height:1.15;font-weight:750;letter-spacing:-.045em;margin:5px 0}.studio h2{font-size:22px;line-height:1.3;font-weight:650;overflow-wrap:anywhere}.studio h3{font-size:14px;font-weight:650;margin-top:20px}.studio p{margin:8px 0;overflow-wrap:anywhere}.eyebrow{font-size:10px;font-weight:750;letter-spacing:.15em;color:var(--muted)}.muted{color:var(--muted);font-size:13px;line-height:1.65}.badge{display:flex;align-items:center;gap:8px;border:1px solid var(--line);border-radius:99px;padding:8px 12px;font-size:12px}.badge i{width:7px;height:7px;background:#64748b;border-radius:50%}.badge i.online{background:#4ade80}
.project-strip{margin-bottom:18px}.section-heading{font-size:13px;font-weight:650}.section-heading small{color:var(--muted);margin-left:5px}.projects{display:flex;gap:8px;overflow-x:auto;padding:10px 1px 4px;scrollbar-width:thin}.project-card{flex:0 0 190px;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px;align-items:stretch;min-width:0}.projects .project-open{flex:1 1 auto;display:grid;gap:5px;min-width:0;text-align:left}.projects .project-delete{flex:0 0 auto;align-self:start;padding:7px 8px;background:transparent;border-color:transparent;color:#ff9aaa;font-size:11px}.projects .project-delete:hover,.project-switcher .delete-project:hover{background:#542b3a;border-color:#a34e66}.project-switcher .delete-project{margin-left:auto;white-space:nowrap;padding:8px 10px;color:#ff9aaa;border-color:#754052;background:#291b29}.project-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:14px}.project-state{font-size:11px;color:var(--muted)}.project-state.complete{color:#86d9b2}.project-state.failed{color:#fb8b9e}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:18px;min-width:0}.create-form{max-width:920px;margin:0 auto;padding:clamp(16px,3vw,30px)}.form-heading{margin-bottom:20px}.form-heading h2{font-size:28px;margin-top:6px;letter-spacing:-.035em}
.studio button{padding:10px 13px;border:1px solid var(--line);border-radius:9px;background:#182335;color:inherit;text-align:left;font-size:13px;overflow-wrap:anywhere;transition:background .15s,border-color .15s}.studio button:hover,.studio button.active{background:#273b5f;border-color:#698dff}.studio button:disabled{opacity:.46;cursor:not-allowed}.studio button.primary{background:#315ee7;border-color:#4f75ef;color:white;font-weight:650;text-align:center}.studio button.primary:hover{background:#426df0}.studio button.compact{padding:8px 12px}.studio button.launch{width:100%;padding:14px;margin-top:16px}
.choice-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.studio label{display:block;margin:12px 0;font-size:13px;font-weight:550;min-width:0}.studio input,.studio textarea,.studio select{display:block;width:100%;padding:12px;margin-top:6px;background:#0b1320;color:inherit;border:1px solid var(--line);border-radius:9px;font:inherit}.studio textarea{resize:vertical}.studio input:focus,.studio textarea:focus,.studio select:focus,.studio button:focus-visible,.studio summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}.field-count{display:block;text-align:right;margin-top:5px;color:var(--muted)}.check{display:flex!important;align-items:flex-start;gap:10px;font-weight:400!important}.check input{width:auto;margin-top:3px}.advanced{padding:12px;border:1px solid var(--line);border-radius:10px;margin:12px 0}.advanced summary{cursor:pointer;font-size:13px}.advanced summary span{color:var(--muted);float:right}.cost-note,.notice,.status-card{padding:12px;border:1px solid var(--line);border-radius:10px;font-size:13px;line-height:1.6}.cost-note{background:#0d1624;color:var(--muted)}.notice{margin:10px 0;background:#26324a}.error{color:#ff9aaa}.status-card{margin:14px 0;background:#19273a}.status-card.complete{border-color:#396a59}.status-card.failed{border-color:#8f4356}.status-card small{display:block;color:var(--muted);margin-top:6px}
.workspace{display:grid;grid-template-columns:minmax(0,260px) minmax(0,1fr);gap:14px;align-items:start}.project-info h2{margin-top:7px}.project-info{min-width:0}.brief{border-top:1px solid var(--line);padding-top:14px;margin-top:15px}.studio button.text-button{padding:4px 8px;background:transparent;border-color:transparent;color:#a6bdff}.brief-text{font-size:13px;color:#c2cee0;line-height:1.65;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden;white-space:pre-wrap}.brief-text.expanded{display:block;max-height:240px;overflow-y:auto;scrollbar-width:thin}.diagnostic{max-height:160px;overflow:auto;font-size:12px}.small-info{border-top:1px solid var(--line);padding-top:12px;margin-top:15px}.revision-list{max-height:200px;overflow:auto}.revision-list button{display:block;width:100%;margin:5px 0;text-overflow:ellipsis;white-space:nowrap;overflow:hidden}
.preview-panel{padding:10px;background:#0b121e}.toolbar{padding:5px 3px 12px}.devices,.actions{display:flex;gap:6px;flex-wrap:wrap}.devices button{border-radius:7px}.preview-frame{background:#070b12;border:1px solid var(--line);border-radius:12px;overflow:hidden;display:flex;justify-content:center}.studio iframe{height:clamp(430px,72vh,1000px);border:0;display:block;background:#fff;max-width:100%;flex-shrink:1}.waiting{max-width:780px;margin:0 auto;padding:clamp(16px,3vw,38px);min-height:440px}.elapsed{font-variant-numeric:tabular-nums;font-size:13px;color:var(--muted)}.progress-track{height:7px;border-radius:8px;background:#26354b;overflow:hidden;margin-top:20px}.progress-track span{display:block;height:100%;background:#7296ff;border-radius:8px;transition:width .3s ease}.progress-track.indeterminate span{width:30%;animation:travel 1.8s ease-in-out infinite}.phase-list{list-style:none;margin:22px 0;padding:0;display:grid;gap:0}.phase-list li{display:flex;align-items:center;gap:12px;min-height:56px;padding:9px 0;color:var(--muted);border-bottom:1px solid #243144}.phase-list li div{min-width:0;flex:1}.phase-list strong{display:block;font-size:14px;font-weight:600}.phase-list small{display:block;font-size:11px;line-height:1.45;margin-top:3px}.phase-dot{height:27px;width:27px;flex:none;border:1px solid #43536d;border-radius:50%;display:grid;place-items:center;font-size:12px}.phase-list li.done{color:#a1d9c1}.phase-list li.done .phase-dot{border-color:#3c8b70;background:#16392d}.phase-list li.working{color:#e0eaff}.phase-list li.working .phase-dot{border:2px solid #7195ff;box-shadow:0 0 0 4px #7195ff22}.phase-live{font-size:11px;color:#a5bcff;white-space:nowrap}.connection{display:grid;gap:4px;font-size:12px;color:var(--muted)}.empty-preview{padding:50px 16px;text-align:center;min-height:300px}
@keyframes travel{0%{transform:translateX(-100%)}100%{transform:translateX(340%)}}@media(prefers-reduced-motion:reduce){.progress-track span{animation:none;transition:none}.studio button{transition:none}}@media(max-width:1050px){.workspace{grid-template-columns:minmax(0,210px) minmax(0,1fr)}}@media(max-width:800px){.workspace,.choice-grid{grid-template-columns:minmax(0,1fr)}.studio{padding:12px}.studio-head{align-items:flex-start}.studio iframe{height:65vh;min-height:360px}.toolbar{justify-content:flex-start}.waiting{padding:14px}.project-info{padding:14px}.advanced summary span{float:none;display:block;margin-top:5px}}

/* Studio-only product layout. Independent inspector and preview scroll areas. */
.studio{--line:#2c394d;--panel:#111a28;--muted:#a0aec2;--workspace-height:clamp(420px,calc(100dvh - 270px),1100px);padding:18px clamp(12px,2vw,26px);max-width:1800px}
.studio-head{margin-bottom:14px}.studio h1{font-size:30px;margin:0}.project-strip{margin-bottom:14px}
.projects{padding:9px 0 3px;gap:8px}.project-card{flex-basis:174px}.projects .project-open{padding:10px 12px;border-radius:12px}.projects .project-open.active{box-shadow:inset 0 0 0 1px #698dff66}
.workspace{grid-template-columns:minmax(0,1fr) minmax(250px,300px);grid-template-areas:"preview inspector";gap:12px;align-items:stretch}
.project-info{grid-area:inspector;max-height:var(--workspace-height);overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;padding:15px;min-height:0}
.preview-panel{grid-area:preview;display:flex;flex-direction:column;min-width:0;height:var(--workspace-height);padding:10px;overflow:hidden}
.inspector-heading{display:flex;align-items:center;justify-content:space-between;gap:8px;padding-bottom:12px}.inspector-heading h2{margin:0;font-size:17px;min-width:0}.inspector-heading .project-state{flex-shrink:0}
.inspector-tabs{display:grid;grid-template-columns:1fr 1fr;gap:4px;padding:4px;background:#0b1320;border-radius:10px;margin-bottom:12px}.inspector-tabs button{text-align:center;border-color:transparent;padding:9px 5px}
.block-editor{border:0;margin:0;padding:0}.block-options{gap:6px;margin:10px 0 16px}.block-options button{min-height:38px;overflow-wrap:normal;word-break:normal;text-align:center;padding:7px 4px;font-size:12px}
.studio textarea{min-height:88px;max-height:180px;resize:vertical}.request-note{font-size:11px;color:var(--muted);margin:7px 0!important}.editor-advanced{padding:9px 10px;margin:8px 0}.editor-advanced button{width:100%;margin-top:5px}
.block-live-heading{display:flex;justify-content:space-between;align-items:center;gap:8px}.block-live-heading span{font-variant-numeric:tabular-nums;color:#a5bcff;font-weight:650}.block-live-status small{display:block;color:var(--muted);margin-top:7px}.block-stale{margin:8px 0 0;color:#e8c58a;font-size:12px}.block-history,.brief{border:1px solid var(--line);border-radius:10px;padding:10px;margin:10px 0 0}.block-history summary,.brief summary{cursor:pointer;font-size:13px;font-weight:600;color:inherit}.project-description{white-space:pre-wrap;line-height:1.6;font-size:13px;overflow-wrap:anywhere}
.toolbar{flex:0 0 auto;padding:0 0 10px;gap:8px;justify-content:space-between}.devices{flex-wrap:nowrap;background:#111a28;padding:3px;border-radius:10px}.devices button{display:grid;place-items:center;width:40px;height:36px;padding:7px;border-color:transparent}.devices svg{width:20px;height:20px}.actions{gap:5px}.actions button{padding:8px 10px;font-size:12px}
.preview-frame{flex:1;min-height:0;align-items:stretch;background:#080e18}.studio iframe{height:100%;min-height:0;flex-shrink:1}.waiting,.empty-preview{overflow:auto;min-height:0;max-height:100%;width:100%}.waiting{padding:clamp(12px,2vw,26px)}.phase-list li{min-height:42px}
@media(min-width:901px) and (max-width:1250px){.workspace{grid-template-columns:minmax(0,1fr) minmax(225px,255px)}}
@media(max-width:900px){.workspace{grid-template-columns:minmax(0,1fr);grid-template-areas:"preview" "inspector"}.preview-panel{height:clamp(350px,64dvh,720px)}.project-info{max-height:none;overflow:visible}.studio{padding:12px}.block-options{grid-template-columns:repeat(auto-fit,minmax(100px,1fr))}}
@media(max-width:480px){.studio h1{font-size:25px}.studio-head{gap:8px}.project-card{flex-basis:148px}.preview-panel{padding:6px}.toolbar{gap:5px}.devices button{width:36px;height:34px}.actions button{padding:7px 6px;font-size:11px}.project-info{padding:12px}.preview-panel{height:clamp(320px,60dvh,620px)}}

.inspector-tabs{grid-template-columns:repeat(3,minmax(0,1fr))}
.version-history{display:grid;gap:8px;min-width:0}
.version-entry{border:1px solid var(--line);border-radius:10px;padding:10px;overflow-wrap:anywhere}
.version-entry.active{border-color:var(--accent)}
.version-heading,.version-preview-label{display:flex;justify-content:space-between;align-items:center;gap:8px}
.version-entry p{margin:5px 0;font-size:12px}
.version-entry small{font-size:11px}
.version-actions{display:flex;gap:5px;flex-wrap:wrap;margin-top:8px}

/* Project picker and creation form: spacious, responsive product UI. */
.project-strip{margin-bottom:22px}
.projects{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,260px),1fr));gap:12px;overflow:visible;padding:12px 0 4px}
.project-card{display:grid;grid-template-columns:minmax(0,1fr) 38px;align-items:center;gap:8px;min-width:0;min-height:88px;padding:8px 10px;border:1px solid var(--line);border-radius:14px;background:linear-gradient(145deg,#141f2f,#101827);transition:border-color .15s,background .15s,transform .15s}
.project-card:hover{border-color:#506888;background:#142034;transform:translateY(-1px)}
.projects .project-open{display:flex;flex-direction:column;justify-content:center;align-items:flex-start;gap:7px;min-width:0;width:100%;min-height:68px;padding:8px 10px;text-align:left;background:transparent;border:1px solid transparent;box-shadow:none}
.projects .project-open:hover{background:#1b2a40;border-color:transparent}
.projects .project-delete{display:grid;place-items:center;align-self:center;justify-self:end;width:36px;height:36px;padding:0;border:1px solid transparent;border-radius:9px;background:transparent;color:#91a0b6}
.projects .project-delete svg{width:17px;height:17px}
.projects .project-delete:hover{background:#542b3a;border-color:#a34e66;color:#ffb4c1}
.project-name{display:-webkit-box;min-height:2.6em;overflow:hidden;text-overflow:ellipsis;white-space:normal;-webkit-line-clamp:2;-webkit-box-orient:vertical;font-size:14px;line-height:1.3;font-weight:650;overflow-wrap:anywhere}
.create-form{width:100%;max-width:1240px;margin:0 auto;padding:clamp(20px,3vw,36px)}
.form-heading{margin-bottom:24px}
.form-heading h2{font-size:30px}
@media(max-width:600px){.projects{grid-template-columns:minmax(0,1fr);gap:9px}.project-card{min-height:78px}.create-form{padding:18px}.form-heading h2{font-size:24px}}

.version-actions button{font-size:11px;padding:6px}
.version-preview-label{font-size:12px;padding:6px 4px;flex-wrap:wrap}

.version-comparison{flex:1;min-height:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;overflow:auto}
.version-comparison section{min-width:0;min-height:0;display:flex;flex-direction:column;gap:6px}
.version-comparison small{color:var(--muted);font-size:12px}
.version-comparison iframe{align-self:center;width:100%;flex:1;min-height:300px;border:1px solid var(--line);border-radius:8px}
@media(max-width:900px){.version-comparison{grid-template-columns:1fr}.version-comparison section{min-height:340px}}

.visual-editor{display:grid;gap:10px;padding-block:12px}
.visual-editor label{min-width:0}
.visual-editor select,.visual-editor input,.visual-editor textarea{width:100%;min-width:0}
.visual-editor .decision-actions{flex-wrap:wrap}
.visual-style-controls{display:grid;gap:8px;border-top:1px solid var(--line);padding-top:10px}
.visual-color{display:flex;align-items:end;gap:8px}.visual-color label{flex:1}.visual-color input{height:34px;padding:3px}

/* Compact workspace: only content scrolls; mode navigation and save actions stay visible. */
.studio{container-type:inline-size;--workspace-height:clamp(400px,calc(100dvh - 200px),1400px);padding:16px clamp(10px,1.5vw,24px);max-width:2200px}
.studio-title{display:grid;gap:4px}.studio-title .eyebrow{font-size:10px;letter-spacing:.13em}
.studio h1{font-size:26px;letter-spacing:-.04em}.studio-head{margin-bottom:14px;gap:12px}
.studio-head-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.studio-connection{display:inline-flex;align-items:center;gap:7px;font-size:12px;color:var(--muted)}
.studio-connection i,.draft-dot{height:7px;width:7px;border-radius:50%;background:#c9a36a;display:inline-block;flex:none}
.studio-connection i.online{background:#75caa5}
.project-switcher{display:flex;align-items:center;gap:10px;margin-bottom:12px;min-width:0}
.project-switcher label{margin:0;color:var(--muted);font-size:12px}
.project-switcher select{width:min(360px,100%);min-width:0;margin:0;padding:8px 10px;text-overflow:ellipsis}
.current-version{font-size:12px;color:var(--muted);white-space:nowrap}
.workspace{grid-template-columns:minmax(0,1fr) minmax(290px,342px);gap:12px}
.workspace.preview-expanded{grid-template-columns:minmax(0,1fr);grid-template-areas:"preview"}
.project-info{display:flex;flex-direction:column;height:var(--workspace-height);max-height:none;overflow:hidden;padding:0;min-width:0}
.inspector-top{flex:none;padding:14px 14px 10px;border-bottom:1px solid var(--line);background:var(--panel)}
.inspector-heading{padding-bottom:12px;align-items:flex-start}.inspector-heading h2{font-size:16px;margin-top:3px}
.mode-label{font-size:11px;color:#91c9ac;white-space:nowrap;margin-top:4px}
.inspector-tabs{grid-template-columns:repeat(2,minmax(0,1fr));margin:0;gap:4px;padding:4px}
.inspector-tabs button{font-size:12px;min-height:36px;white-space:normal;display:flex;align-items:center;justify-content:center;gap:6px}
.inspector-body{flex:1;min-height:0;min-width:0;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;padding:12px 14px}
.inspector-body label{margin:9px 0;font-size:12px}.inspector-body input,.inspector-body select,.inspector-body textarea{padding:9px 10px;margin-top:5px}
.inspector-footer{flex:none;border-top:1px solid var(--line);padding:12px 14px;background:var(--panel);display:grid;gap:9px;min-width:0}
.inspector-footer small{font-size:11px;line-height:1.45;color:var(--muted)}
.footer-caption{display:flex;align-items:center;justify-content:space-between;gap:6px;font-size:12px;flex-wrap:wrap}
.footer-caption span{color:var(--muted);font-size:11px}
.inspector-footer .decision-actions{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.6fr);gap:7px}
.inspector-footer .compare-actions{grid-template-columns:repeat(2,minmax(0,1fr))}
.inspector-footer button{text-align:center;min-height:38px;padding:8px 7px;font-size:12px}
.visual-editor{gap:7px;padding:0}.visual-editor>input{margin-top:0}
.editor-hint{font-size:12px;line-height:1.5;color:var(--muted)}
.visual-style-controls{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px 10px;margin-top:2px}
.visual-style-controls>.section-heading{grid-column:1/-1}
.visual-style-controls label{margin:0;min-width:0;line-height:1.35}
.visual-style-controls select{font-size:12px;padding:8px 5px}
.visual-color{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px;align-items:end}
.visual-color input{height:34px;padding:2px}
.visual-color .text-button{font-size:10px;padding:6px 2px}
.preview-panel{padding:10px;height:var(--workspace-height)}
.preview-title{display:grid;gap:2px;min-width:0}.preview-title strong{font-size:13px;font-weight:650}.preview-title small{font-size:11px;color:var(--muted)}
.toolbar{flex-wrap:wrap;gap:8px;padding:0 2px 10px}.devices button{width:36px;height:34px}.actions{justify-content:flex-end;flex-wrap:wrap}
.preview-job-status{display:flex;align-items:center;gap:10px;font-size:12px;color:var(--muted);padding:6px 3px 10px}
.preview-job-status .progress-track{flex:1;margin:0;height:5px;min-width:30px}
.preview-frame{min-width:0}.studio iframe{width:100%;max-width:100%}
@container(max-width:1000px){.workspace{grid-template-columns:minmax(0,1fr) minmax(270px,300px)}.preview-title{display:none}.studio-head{margin-bottom:10px}}
@container(max-width:690px){.workspace{grid-template-columns:minmax(0,1fr);grid-template-areas:"preview" "inspector"}.preview-panel{height:clamp(320px,58dvh,700px)}.project-info{height:auto;max-height:none;overflow:visible}.inspector-body{overflow:visible}.inspector-footer{position:sticky;bottom:0;z-index:2;border-radius:0 0 16px 16px}.project-switcher{flex-wrap:wrap}.project-switcher select{flex:1 1 180px}.project-switcher .delete-project{margin-left:0}.preview-title{display:grid}.studio-head-actions{gap:8px}.studio-connection{font-size:11px}}
@container(max-width:420px){.studio-head-actions{width:100%;justify-content:space-between}.preview-title{display:none}.toolbar{justify-content:space-between}.actions button{font-size:11px;padding:7px 6px}.visual-style-controls{grid-template-columns:minmax(0,1fr)}}

.site-kind{border:1px solid var(--line);border-radius:12px;padding:12px;min-width:0;margin:0}
.kind-choices{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.kind-choices button{display:grid;gap:4px;text-align:left;padding:12px;min-width:0}
.kind-choices small{color:var(--muted);font-size:11px;line-height:1.4}
.page-plan{display:none!important}
.page-plan-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto;align-items:end;gap:8px}
.page-plan-row label{margin:0;min-width:0}.page-plan-row input{width:100%;min-width:0}
.page-plan-row button{margin-bottom:2px;min-height:36px}
.preview-pages{display:flex;align-items:center;gap:10px;justify-content:space-between;padding:0 2px 9px;min-width:0}
.preview-pages label{display:flex;align-items:center;gap:8px;margin:0;min-width:0;font-size:12px}
.preview-pages select{margin:0;width:clamp(120px,22vw,250px);max-width:100%;min-width:0;padding:6px 8px}
.preview-pages small{color:var(--muted);font-size:11px;overflow-wrap:anywhere}
@container(max-width:420px){.kind-choices,.page-plan-row{grid-template-columns:minmax(0,1fr)}.preview-pages{flex-wrap:wrap}}

.draft-tools{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}
.draft-tools button{flex:1}

/* Studio editor workspace, scoped to this module. */
.inspector-tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:5px}
.inspector-tabs button{min-width:0;text-align:center;padding:8px 4px}
.editor-pages-panel,.editor-page-list,.editor-scope-list{display:grid;gap:8px;min-width:0}
.editor-page-list button,.editor-scope-list button{display:flex;align-items:flex-start;justify-content:space-between;gap:8px;flex-wrap:wrap;width:100%;min-width:0}
.editor-page-list small,.editor-scope-list small,.editor-chat-entry small{color:var(--muted);font-size:11px;overflow-wrap:anywhere}
.editor-chat{display:grid;gap:12px;max-height:300px;overflow:auto;overscroll-behavior:contain;padding:2px 3px 8px;min-width:0}
.editor-chat-entry{display:grid;gap:6px;min-width:0}
.editor-chat-request,.editor-chat-result{padding:9px 10px;border-radius:10px;overflow-wrap:anywhere;min-width:0}
.editor-chat-request{background:#263955;margin-left:12px}
.editor-chat-result{border:1px solid var(--line);margin-right:12px;font-size:12px}
.editor-chat-entry p{margin:5px 0;font-size:12px;white-space:pre-wrap}

.editor-media-panel{min-width:0}
.editor-media-preview{display:block;width:100%;max-height:210px;object-fit:contain;border-radius:10px;background:#0b1320;border:1px solid var(--line);margin:10px 0}

.editor-structure-panel{display:grid;gap:8px;padding-top:12px;border-top:1px solid var(--line);min-width:0}
.structure-row{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;min-width:0;border-bottom:1px solid var(--line);padding:6px 0}
.structure-row strong{font-size:12px;overflow-wrap:anywhere;min-width:0}
.structure-actions{display:flex;gap:4px;flex-wrap:wrap}.structure-actions button{padding:5px 8px}

.version-pages{margin:8px 0;font-size:12px;overflow-wrap:anywhere}.version-pages summary{cursor:pointer}.version-pages ul{padding-left:18px;margin:6px 0}.version-page-diff{font-size:12px;margin:6px 12px;color:var(--muted);overflow-wrap:anywhere}
</style>
