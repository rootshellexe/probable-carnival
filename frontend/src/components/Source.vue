<script setup lang="ts">
defineProps<{ source: string }>()
</script>

<template>
  <span class="rounded px-1.5 py-0.5 text-[10px] font-bold tracking-wide"
    :class="source === 'live' ? 'bg-emerald-600 text-white' : 'bg-amber-400 text-amber-950'">
    {{ source === 'live' ? 'LIVE' : 'SIMULATED' }}</span>
</template>
