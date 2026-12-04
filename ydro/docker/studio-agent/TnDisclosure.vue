<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
const props=defineProps({label:{type:String,required:true},closeOutside:{type:Boolean,default:false}})
const root=ref(null)
const trigger=ref(null)
function close(focus=false){
  if(!root.value?.open)return
  root.value.open=false
  if(focus)trigger.value?.focus()
}
function onEscape(event){
  if(!root.value?.open)return
  event.stopPropagation()
  event.preventDefault()
  close(true)
}
function outside(event){
  if(props.closeOutside&&root.value&&!root.value.contains(event.target))close()
}
function select(event){
  if(props.closeOutside&&event.target.closest('a[href]'))close()
}
onMounted(()=>document.addEventListener('pointerdown',outside,true))
onBeforeUnmount(()=>document.removeEventListener('pointerdown',outside,true))
</script>
<template>
  <details ref="root" class="tn-disclosure group box-border min-w-0 max-w-full" @keydown.esc="onEscape" @click="select">
    <summary ref="trigger" class="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 rounded-lg px-3 py-2 font-medium focus-visible:outline-2 focus-visible:outline-offset-2">
      <span class="min-w-0 wrap-break-word">{{ label }}</span>
      <svg class="size-4 shrink-0 transition-transform group-open:rotate-180 motion-reduce:transition-none" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="m5 7 5 5 5-5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </summary>
    <div class="box-border min-w-0 max-w-full space-y-2 px-3 pb-3 pt-1"><slot /></div>
  </details>
</template>
<style scoped>
summary::-webkit-details-marker{display:none}
</style>
