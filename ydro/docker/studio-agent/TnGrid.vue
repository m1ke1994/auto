<script setup>
import { computed } from 'vue'
const props=defineProps({columns:{type:Number,default:3,validator:n=>[1,2,3,4].includes(n)},dense:{type:Boolean,default:false}})
const variants={1:'grid-cols-1',2:'grid-cols-1 md:grid-cols-2',3:'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3',4:'grid-cols-1 sm:grid-cols-2 xl:grid-cols-4'}
const variant=computed(()=>variants[props.columns]||variants[3])
</script>
<template>
  <div class="grid box-border w-full min-w-0 max-w-full *:min-w-0" :class="[variant,dense?'gap-3 sm:gap-4':'gap-5 md:gap-8']">
    <slot />
  </div>
</template>
