<script setup lang="ts">
import { OUTCOME } from '../lib/ui'
defineProps<{ outcome: string }>()
</script>

<template>
  <span class="inline-block whitespace-nowrap rounded border px-2 py-0.5 text-xs font-semibold"
    :class="(OUTCOME[outcome] ?? OUTCOME.pending).cls" :title="(OUTCOME[outcome] ?? OUTCOME.pending).hint">
    {{ (OUTCOME[outcome] ?? { label: outcome }).label }}</span>
</template>
