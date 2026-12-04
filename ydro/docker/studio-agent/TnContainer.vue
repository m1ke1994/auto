<script setup>
defineProps({wide:{type:Boolean,default:false}})
</script>
<template>
  <div class="mx-auto box-border w-full min-w-0 px-4 sm:px-6 lg:px-10" :class="wide?'max-w-[96rem]':'max-w-7xl'">
    <slot />
  </div>
</template>
