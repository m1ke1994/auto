<script setup>
import { computed, ref, onMounted, onBeforeUnmount } from 'vue'
const props=defineProps({
  items:{type:Array,required:true},
  mode:{type:String,default:'horizontal'},
  label:{type:String,default:'Галерея'},
  previousLabel:{type:String,default:'Предыдущий слайд'},
  nextLabel:{type:String,default:'Следующий слайд'}
})
const modes=['narrative','horizontal','stack','showcase','chapter','editorial']
const variant=computed(()=>modes.includes(props.mode)?props.mode:'horizontal')
const slides=computed(()=>props.items.slice(0,12))
const track=ref(null),active=ref(0)
let observer,raf=0,query,wheelUntil=0,wheelDirection=0
const children=()=>Array.from(track.value?.children||[]).filter(e=>e.hasAttribute('data-tn-slide'))
function measure(){
  raf=0
  const el=track.value
  if(!el)return
  const rect=el.getBoundingClientRect()
  const center=rect.left+el.clientLeft+el.clientWidth/2
  const list=children()
  if(!list.length)return
  if(el.scrollLeft<=2){active.value=0;return}
  if(el.scrollLeft>=el.scrollWidth-el.clientWidth-2){active.value=list.length-1;return}
  let closest=Infinity
  list.forEach((child,i)=>{
    const box=child.getBoundingClientRect()
    const d=Math.abs(box.left+box.width/2-center)
    if(d<closest){closest=d;active.value=i}
  })
}
function schedule(){if(!raf)raf=requestAnimationFrame(measure)}
function go(index){
  const el=track.value,list=children()
  if(!el||!list.length)return
  const i=Math.max(0,Math.min(list.length-1,index))
  const child=list[i]
  const box=child.getBoundingClientRect(), viewport=el.getBoundingClientRect()
  const left=el.scrollLeft+box.left+box.width/2-(viewport.left+el.clientLeft+el.clientWidth/2)
  el.scrollTo({left:Math.max(0,Math.min(el.scrollWidth-el.clientWidth,left)),behavior:query?.matches?'instant':'smooth'})
  schedule()
}
// Wheel is handled locally, never on window/document. Horizontal trackpads,
// touch and Shift+wheel keep native scrolling. Release vertical scroll at edges.
function wheel(event){
  const el=track.value
  if(!el||slides.value.length<2||event.ctrlKey||event.metaKey||event.shiftKey||event.defaultPrevented||!event.cancelable)return
  if(Math.abs(event.deltaX)>=Math.abs(event.deltaY)||!event.deltaY)return
  if(event.target instanceof Element&&event.target.closest('input,textarea,select,[contenteditable=true]'))return
  const direction=Math.sign(event.deltaY),max=el.scrollWidth-el.clientWidth
  // A full-width slide can be centered a few pixels before the physical
  // scroll limit (the trailing gap). Use the selected slide as well as the
  // pixel edge, otherwise wheel input can be trapped on that final slide.
  if(max<=2||(direction<0&&(active.value===0||el.scrollLeft<=2))||(direction>0&&(active.value===slides.value.length-1||el.scrollLeft>=max-2)))return
  event.preventDefault()
  const now=performance.now()
  if(now<wheelUntil&&direction===wheelDirection)return
  wheelUntil=now+420;wheelDirection=direction
  go(active.value+direction)
}
function key(event){
  if(event.key==='ArrowRight'){event.preventDefault();go(active.value+1)}
  else if(event.key==='ArrowLeft'){event.preventDefault();go(active.value-1)}
  else if(event.key==='Home'){event.preventDefault();go(0)}
  else if(event.key==='End'){event.preventDefault();go(slides.value.length-1)}
}
onMounted(()=>{
  query=matchMedia('(prefers-reduced-motion: reduce)')
  if(typeof ResizeObserver==='function'){observer=new ResizeObserver(schedule);observer.observe(track.value)}
  track.value?.addEventListener('wheel',wheel,{passive:false})
  schedule()
})
onBeforeUnmount(()=>{track.value?.removeEventListener('wheel',wheel);observer?.disconnect();cancelAnimationFrame(raf)})
</script>

<template>
  <div class="tn-carousel" :class="'tn-carousel--'+variant" data-tn-carousel data-tn-carousel-runtime="2" :data-tn-carousel-mode="variant" :data-tn-active="active" :aria-label="label" role="region">
    <div v-if="slides.length>1" class="tn-carousel-controls">
      <span class="tn-carousel-count" aria-live="polite">{{ String(active+1).padStart(2,'0') }} / {{ String(slides.length).padStart(2,'0') }}</span>
      <div class="tn-carousel-dots">
        <button v-for="(_,index) in slides" :key="index" type="button" :aria-label="label+' '+(index+1)" :aria-current="active===index?'true':undefined" @click="go(index)"></button>
      </div>
      <button type="button" data-tn-carousel-prev :disabled="active===0" :aria-label="previousLabel" @click="go(active-1)">←</button>
      <button type="button" data-tn-carousel-next :disabled="active===slides.length-1" :aria-label="nextLabel" @click="go(active+1)">→</button>
    </div>
    <div ref="track" class="tn-carousel-track" data-tn-carousel-track tabindex="0" @scroll.passive="schedule" @keydown.self="key">
      <article v-for="(item,index) in slides" :key="index" class="tn-carousel-slide" data-tn-slide :data-active="index===active">
        <slot name="slide" :item="item" :index="index" :active="index===active">
          <div class="tn-carousel-copy">
          <img v-if="item.image" :class="item.fit==='contain'?'tn-carousel-image--contain':'tn-carousel-image--cover'" :src="item.image" :alt="item.alt||''" loading="lazy">
            <p v-if="item.kicker" class="tn-carousel-kicker">{{ item.kicker }}</p>
            <h3>{{ item.title }}</h3>
            <p>{{ item.text }}</p>
          </div>
        </slot>
      </article>
    </div>
  </div>
</template>

<style scoped>
.tn-carousel{width:100%;max-width:100%;min-width:0;overflow-x:hidden;overflow-y:visible;clip-path:inset(0);contain:layout paint;--tn-slide-width: min(58%, 720px);--tn-slide-gap:clamp(12px,2.5vw,32px);--tn-content-max:1280px;--tn-side-pad:clamp(16px,4vw,64px);--tn-card-radius:22px;--tn-media-ratio: 4/3}
.tn-carousel-track{display:flex;position:relative;direction:ltr;align-items:stretch;gap:var(--tn-slide-gap);overflow-x:auto;overflow-y:hidden;contain:layout paint;scroll-snap-type:x mandatory;overscroll-behavior-inline:contain;scrollbar-width:none!important;-ms-overflow-style:none;max-width:100%;min-width:0;width:100%;padding:8px 0 20px;box-sizing:border-box;touch-action:pan-x pan-y}
.tn-carousel-track::-webkit-scrollbar{display:none!important;width:0!important;height:0!important}
.tn-carousel-track::before,.tn-carousel-track::after{content:'';flex:0 0 max(0px,calc((100% - min(var(--tn-slide-width), 720px, 72%))/2 - var(--tn-slide-gap)))}
.tn-carousel-slide{flex:0 0 min(var(--tn-slide-width), 720px, 72%);min-width:0;box-sizing:border-box;scroll-snap-align:center;border-radius:var(--tn-slide-radius,var(--tn-card-radius));overflow:hidden;background:var(--tn-slide-bg,transparent);display:flex}
.tn-carousel-copy{padding:clamp(16px,3vw,36px);width:100%;min-width:0;display:flex;flex-direction:column;align-items:stretch}
.tn-carousel-copy img{display:block;width:100%;aspect-ratio:var(--tn-media-ratio);height:clamp(160px, 30vw, 380px);max-height:42vh;object-fit:cover;border-radius:calc(var(--tn-slide-radius,22px)*.65);flex:none}
.tn-carousel-copy img.tn-carousel-image--contain{object-fit:contain;background:var(--tn-media-bg,#f4f0e9)}
.tn-carousel-copy h3{font-size:clamp(1.35rem,3.4vw,3rem);line-height:1.08;margin:.6em 0 .35em;letter-spacing:-.035em}
.tn-carousel-copy p{max-width:58ch;line-height:1.6;margin:.4em 0}
.tn-carousel-kicker,.tn-carousel-count{font-size:.78rem;letter-spacing:.12em;font-variant-numeric:tabular-nums}
.tn-carousel-controls{display:grid;grid-template-columns:auto minmax(0,1fr) 44px 44px;align-items:center;gap:10px;padding:0 clamp(16px,3vw,48px) 14px}
.tn-carousel-dots{display:flex;gap:8px;flex:1;flex-wrap:wrap;justify-content:center;min-width:0}
.tn-carousel-controls button{font:inherit;color:inherit;border:1px solid currentColor;background:transparent;border-radius:999px;min-width:44px;min-height:44px;cursor:pointer}
.tn-carousel-controls button:disabled{opacity:.35;cursor:default}
.tn-carousel-dots button{min-width:24px;min-height:24px;border:0;position:relative}
.tn-carousel-dots button::after{content:'';position:absolute;inset:8px;border-radius:999px;background:currentColor;opacity:.35}
.tn-carousel-dots button[aria-current=true]::after{opacity:1}
.tn-carousel-track:focus-visible{outline:2px solid currentColor;outline-offset:-2px}.tn-carousel-controls button:focus-visible{outline:2px solid currentColor;outline-offset:2px}
.tn-carousel--narrative{--tn-slide-width: min(64%, 720px);--tn-slide-radius:0px}
.tn-carousel--narrative .tn-carousel-copy{min-height:clamp(200px,35vh,360px);display:flex;flex-direction:column;justify-content:center}
.tn-carousel--horizontal{--tn-slide-width: min(58%, 680px)}
.tn-carousel--stack{--tn-slide-width: min(62%, 720px)}
.tn-carousel--stack .tn-carousel-slide{border:1px solid color-mix(in srgb,currentColor 16%,transparent);box-shadow:0 8px 24px #0002;transform:none;transition:transform .45s ease}
.tn-carousel--stack .tn-carousel-slide[data-active=true]{transform:scale(1)}
.tn-carousel--showcase{--tn-slide-width: min(58%, 680px)}
.tn-carousel--showcase .tn-carousel-slide{transform:none;transition:transform .5s ease}
.tn-carousel--showcase .tn-carousel-slide[data-active=true]{transform:scale(1)}
.tn-carousel--chapter{--tn-slide-width: min(64%, 720px);--tn-slide-radius:12px}
.tn-carousel--chapter .tn-carousel-copy{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:center;gap:16px}
.tn-carousel--chapter .tn-carousel-copy img{grid-row:span 3;max-height:none}
.tn-carousel--editorial{--tn-slide-width: min(54%, 640px);--tn-slide-radius:2px}
.tn-carousel--editorial .tn-carousel-copy{padding:clamp(12px,2vw,24px)}
@media(max-width:640px){.tn-carousel{--tn-slide-width:90%;--tn-slide-gap:12px;--tn-media-ratio:4/5}.tn-carousel--narrative,.tn-carousel--chapter{--tn-slide-width:88%}.tn-carousel .tn-carousel-slide{flex-basis:min(var(--tn-slide-width),88%)}.tn-carousel-track::before,.tn-carousel-track::after{flex-basis:max(0px,calc((100% - min(var(--tn-slide-width),88%))/2 - var(--tn-slide-gap)))}.tn-carousel--chapter .tn-carousel-copy{display:block}.tn-carousel-controls{grid-template-columns:auto minmax(0,1fr) 44px 44px;gap:6px;padding-inline:0}.tn-carousel-dots{justify-content:flex-start;gap:4px}.tn-carousel-dots button{min-width:20px;min-height:20px}.tn-carousel-dots button::after{inset:7px}}
.tn-carousel-slide :slotted(*){min-width:0;width:100%;box-sizing:border-box;align-self:stretch}.tn-carousel-slide :deep(img){display:block;width:100%;height:clamp(150px,28vw,360px);max-height:42vh;object-fit:cover;object-position:center;aspect-ratio:4/3}.tn-carousel-slide :deep(img.tn-carousel-image--contain){object-fit:contain}@media(max-width:640px){.tn-carousel-slide :deep(img){height:clamp(150px,52vw,260px)}}
@media(prefers-reduced-motion:reduce){.tn-carousel-slide{transform:none!important;transition:none!important}}
</style>
