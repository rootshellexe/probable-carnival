<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, type ResourceRow } from '../lib/api'
import { useApp } from '../lib/store'
import { OUTCOME, ago, money } from '../lib/ui'
import Outcome from '../components/Outcome.vue'
import Source from '../components/Source.vue'
import ScanBar from '../components/ScanBar.vue'

const app = useApp()
const rows = ref<ResourceRow[]>([])
const error = ref('')
const f = ref({ source: '', type: '', outcome: '', q: '', mine: false })

async function load() {
  try { rows.value = await api.get('/api/resources'); error.value = '' } catch (e: any) { error.value = e.message }
}
onMounted(load)
watch(() => app.tick, load)

const counts = computed(() => {
  const c: Record<string, number> = {}
  for (const r of rows.value) c[r.outcome] = (c[r.outcome] || 0) + 1
  return c
})
const shown = computed(() => rows.value.filter(r =>
  (!f.value.source || r.source === f.value.source) &&
  (!f.value.type || r.type === f.value.type) &&
  (!f.value.outcome || r.outcome === f.value.outcome) &&
  (!f.value.mine || (r.owner || '').toLowerCase() === app.actor.toLowerCase()) &&
  (!f.value.q || `${r.name} ${r.native_id} ${r.owner} ${r.link}`.toLowerCase().includes(f.value.q.toLowerCase()))))
const order = ['candidate', 'insufficient', 'excluded', 'active', 'snoozed', 'kept']
</script>

<template>
  <div class="space-y-4">
    <ScanBar />

    <div class="grid grid-cols-2 gap-3 md:grid-cols-6">
      <button v-for="o in order" :key="o" class="card text-left transition hover:border-slate-400"
        :class="f.outcome === o ? 'ring-2 ring-slate-900' : ''" @click="f.outcome = f.outcome === o ? '' : o">
        <div class="text-2xl font-bold">{{ counts[o] || 0 }}</div>
        <div class="text-xs font-semibold">{{ OUTCOME[o].label }}</div>
        <div class="mt-1 text-[11px] leading-tight text-slate-500">{{ OUTCOME[o].hint }}</div>
      </button>
    </div>

    <div class="card">
      <div class="mb-3 flex flex-wrap items-center gap-2">
        <input v-model="f.q" placeholder="Search name, id, owner, PR…" class="input w-64" />
        <select v-model="f.source" class="input"><option value="">All data</option><option value="live">Live AWS</option><option value="demo">Simulated</option></select>
        <select v-model="f.type" class="input"><option value="">All types</option><option value="ec2">EC2</option><option value="rds">RDS</option><option value="ebs">EBS</option></select>
        <label class="flex items-center gap-1 text-sm"><input type="checkbox" v-model="f.mine" :disabled="!app.actor" /> Owned by me</label>
        <span class="ml-auto text-xs text-slate-500">{{ shown.length }} of {{ rows.length }}</span>
      </div>
      <div v-if="error" class="text-sm text-rose-700">{{ error }}</div>
      <div class="overflow-x-auto">
        <table class="w-full">
          <thead class="border-b border-slate-200">
            <tr><th class="th">Resource</th><th class="th">Outcome</th><th class="th">Linked work</th><th class="th">Likely owner</th>
              <th class="th">AI view</th><th class="th text-right">Est. /month</th><th class="th">Age</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in shown" :key="r.id" class="cursor-pointer border-b border-slate-100 hover:bg-slate-50"
              @click="$router.push(`/resource/${encodeURIComponent(r.id)}`)">
              <td class="td">
                <div class="flex items-center gap-2"><Source :source="r.source" />
                  <span class="font-medium">{{ r.name }}</span></div>
                <div class="text-xs text-slate-500">{{ r.type.toUpperCase() }} · {{ r.size }} · {{ r.state }}
                  <span v-if="r.name !== r.native_id"> · {{ r.native_id }}</span></div>
              </td>
              <td class="td"><Outcome :outcome="r.outcome" />
                <div v-if="r.blocked_by.length" class="mt-1 text-[11px] text-slate-500">{{ r.blocked_by.join(', ') }}</div></td>
              <td class="td">{{ r.link || '—' }}
                <div class="text-[11px] text-slate-500">{{ r.link_status === 'none' ? 'no link found' : r.link_status }}</div></td>
              <td class="td">{{ r.owner }}
                <div class="text-[11px]" :class="(r.owner_confidence ?? 0) < 0.6 ? 'text-amber-700' : 'text-slate-500'">
                  confidence {{ r.owner_confidence?.toFixed(2) }}</div></td>
              <td class="td"><span class="text-violet-700">{{ r.verdict?.replace(/_/g, ' ') }}</span>
                <div class="text-[11px] text-slate-500">AI-assessed {{ r.ai_confidence?.toFixed(2) }}</div></td>
              <td class="td text-right tabular-nums">{{ money(r.monthly_cost_est) }}</td>
              <td class="td whitespace-nowrap text-xs text-slate-500">{{ ago(r.created_at) }}</td>
            </tr>
            <tr v-if="!shown.length"><td colspan="7" class="td py-8 text-center text-slate-500">
              {{ rows.length ? 'Nothing matches these filters.' : 'No resources yet. Run a scan.' }}</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
