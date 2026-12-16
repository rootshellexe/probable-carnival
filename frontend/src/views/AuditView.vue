<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../lib/api'

const events = ref<any[]>([])
const kind = ref('')
const actor = ref('')
async function load() {
  const q = new URLSearchParams()
  if (kind.value) q.set('kind', kind.value)
  if (actor.value) q.set('actor', actor.value)
  events.value = await api.get(`/api/audit?${q}`)
}
onMounted(load)
const kinds = ['recommendation', 'action_approve', 'action_keep', 'action_snooze', 'action_clarify',
  'action_flag_false_positive', 'action_cancel', 'scan_completed', 'resource_discovered', 'resource_gone', 'scope_changed']
const short = (rid: string | null) => rid ? rid.split(':').slice(-1)[0] : ''
const fmt = computed(() => (d: Record<string, any>) =>
  Object.entries(d).filter(([, v]) => v !== null && v !== '' && !(Array.isArray(v) && !v.length))
    .map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : v}`).join(' · '))
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold">Audit log</h1>
      <p class="text-sm text-slate-600">Append-only: every recommendation, decision and block, with who, when and the evidence hash it was based on.</p>
    </div>
    <div class="card">
      <div class="mb-3 flex gap-2">
        <select v-model="kind" class="input" @change="load"><option value="">All events</option><option v-for="k in kinds" :key="k" :value="k">{{ k }}</option></select>
        <input v-model="actor" placeholder="actor" class="input w-40" @change="load" />
      </div>
      <table class="w-full">
        <thead class="border-b border-slate-200"><tr><th class="th">When</th><th class="th">Actor</th><th class="th">Event</th><th class="th">Resource</th><th class="th">Detail</th><th class="th">Evidence</th></tr></thead>
        <tbody>
          <tr v-for="e in events" :key="e.id" class="border-b border-slate-100">
            <td class="td whitespace-nowrap text-xs">{{ new Date(e.ts + (e.ts.includes('+') ? '' : 'Z')).toLocaleString() }}</td>
            <td class="td text-sm">{{ e.actor }}</td>
            <td class="td text-sm font-medium" :class="e.detail?.result === 'blocked' ? 'text-rose-700' : ''">{{ e.kind }}</td>
            <td class="td text-sm"><RouterLink v-if="e.resource_id" :to="`/resource/${encodeURIComponent(e.resource_id)}`" class="text-sky-700 hover:underline">{{ short(e.resource_id) }}</RouterLink></td>
            <td class="td max-w-xl text-xs text-slate-600">{{ fmt(e.detail) }}</td>
            <td class="td font-mono text-[10px] text-slate-400">{{ e.evidence_hash?.slice(0, 10) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
