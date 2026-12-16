<script setup lang="ts">
import { computed, ref } from 'vue'
import { useApp } from '../lib/store'
import { ago } from '../lib/ui'

const app = useApp()
const running = computed(() => app.scan && ['queued', 'running'].includes(app.scan.status))
const err = ref('')
async function run() {
  err.value = ''
  try { await app.runScan() } catch (e: any) { err.value = e.message }
}
</script>

<template>
  <div class="card flex flex-wrap items-center gap-4">
    <button class="btn btn-primary" :disabled="!!running" @click="run">
      {{ running ? 'Scanning…' : 'Run scan now' }}</button>
    <div v-if="running" class="min-w-64 flex-1">
      <div class="mb-1 text-xs text-slate-600">{{ app.scan!.step || 'Queued' }} · partial results appear as they are found</div>
      <div class="h-2 overflow-hidden rounded bg-slate-200">
        <div class="h-full bg-violet-600 transition-all" :style="{ width: app.scan!.progress + '%' }"></div>
      </div>
    </div>
    <div v-else-if="app.scan" class="text-sm text-slate-600">
      Last scan #{{ app.scan.id }} ({{ app.scan.trigger }}):
      <b :class="app.scan.status === 'failed' ? 'text-rose-700' : ''">{{ app.scan.status }}</b>
      {{ ago(app.scan.finished_at || app.scan.started_at) }}
      <span v-if="app.scan.summary?.resources != null"> · {{ app.scan.summary.resources }} resources analysed</span>
      <span v-if="app.scan.error" class="text-rose-700"> · {{ app.scan.error }}</span>
    </div>
    <div v-else class="text-sm text-slate-500">No scan yet.</div>
    <div v-if="app.scan?.warnings?.length" class="w-full text-xs text-amber-800">
      <div v-for="w in app.scan.warnings" :key="w">⚠ {{ w }}</div>
    </div>
    <div v-if="err" class="w-full text-sm text-rose-700">{{ err }}</div>
  </div>
</template>
