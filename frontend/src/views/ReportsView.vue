<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../lib/api'
import { money } from '../lib/ui'
import Outcome from '../components/Outcome.vue'
import Source from '../components/Source.vue'

const rep = ref<any>(null)
const error = ref('')
const f = ref({ owner: '', type: '', source: '' })
onMounted(async () => {
  try { rep.value = await api.get('/api/reports') } catch (e: any) { error.value = e.message }
})
const rows = computed(() => (rep.value?.rows ?? []).filter((r: any) =>
  (!f.value.owner || (r.owner || '').toLowerCase().includes(f.value.owner.toLowerCase())) &&
  (!f.value.type || r.type === f.value.type) && (!f.value.source || r.source === f.value.source)))
const byOwner = computed(() => {
  const m: Record<string, { n: number; cand: number; cost: number }> = {}
  for (const r of rows.value) {
    const k = r.owner || 'unknown'
    m[k] ??= { n: 0, cand: 0, cost: 0 }
    m[k].n++
    if (r.outcome === 'candidate') { m[k].cand++; m[k].cost += r.monthly_cost_est }
  }
  return Object.entries(m).filter(([, v]) => v.cost > 0).sort((a, b) => b[1].cost - a[1].cost)
})
const maxCost = computed(() => Math.max(1, ...byOwner.value.map(([, v]) => v.cost)))
</script>

<template>
  <div v-if="error" class="card text-rose-700">{{ error }}</div>
  <div v-else-if="rep" class="space-y-4">
    <div class="flex flex-wrap items-end gap-3">
      <div>
        <h1 class="text-xl font-bold">Cost and outcome report</h1>
        <p class="text-sm text-slate-600">For FinOps, security and leadership. Estimates are labelled; nothing here is a claimed saving.</p>
      </div>
      <a href="/api/reports.csv" class="btn ml-auto">Export CSV</a>
    </div>

    <div class="grid grid-cols-2 gap-3 md:grid-cols-5">
      <div class="card"><div class="text-2xl font-bold">{{ rep.totals.resources }}</div>
        <div class="text-xs text-slate-500">resources in scope ({{ rep.totals.live }} live, {{ rep.totals.demo }} simulated)</div></div>
      <div class="card"><div class="text-2xl font-bold">{{ rep.totals.by_outcome.candidate || 0 }}</div>
        <div class="text-xs text-slate-500">candidates awaiting review</div></div>
      <div class="card"><div class="text-2xl font-bold">{{ money(rep.totals.candidate_cost_est) }}</div>
        <div class="text-xs text-slate-500">estimated monthly cost of candidates</div></div>
      <div class="card border-amber-300 bg-amber-50"><div class="text-2xl font-bold text-amber-900">n/a</div>
        <div class="text-xs text-amber-900">verified savings. {{ rep.totals.verified_note }}</div></div>
      <div class="card"><div class="text-2xl font-bold">{{ rep.decisions.acceptance_rate == null ? '—' : Math.round(rep.decisions.acceptance_rate * 100) + '%' }}</div>
        <div class="text-xs text-slate-500">acceptance rate ({{ rep.decisions.approved }} approved, {{ rep.decisions.kept }} kept,
          {{ rep.decisions.false_positives }} false positives, {{ rep.decisions.blocked }} blocked)</div></div>
    </div>

    <div class="grid gap-4 lg:grid-cols-3">
      <div class="card">
        <div class="h2">Outcomes</div>
        <div v-for="(n, o) in rep.totals.by_outcome" :key="o" class="mb-1 flex items-center gap-2 text-sm">
          <Outcome :outcome="String(o)" /><span class="ml-auto tabular-nums">{{ n }}</span></div>
      </div>
      <div class="card lg:col-span-2">
        <div class="h2">Candidate cost by likely owner (estimate)</div>
        <div v-for="[o, v] in byOwner" :key="o" class="mb-1.5 grid grid-cols-[10rem_1fr_6rem] items-center gap-2 text-sm">
          <span class="truncate">{{ o }}</span>
          <div class="h-3 rounded bg-slate-100"><div class="h-3 rounded bg-emerald-500" :style="{ width: (v.cost / maxCost * 100) + '%' }"></div></div>
          <span class="text-right tabular-nums">{{ money(v.cost) }}</span>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="mb-3 flex flex-wrap gap-2">
        <input v-model="f.owner" placeholder="Filter by owner / team" class="input w-52" />
        <select v-model="f.type" class="input"><option value="">All types</option><option value="ec2">EC2</option><option value="rds">RDS</option><option value="ebs">EBS</option></select>
        <select v-model="f.source" class="input"><option value="">All data</option><option value="live">Live</option><option value="demo">Simulated</option></select>
      </div>
      <table class="w-full">
        <thead class="border-b border-slate-200"><tr><th class="th">Resource</th><th class="th">Owner</th><th class="th">Outcome</th>
          <th class="th text-right">Estimated /mo</th><th class="th text-right">Verified /mo</th><th class="th"></th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.id" class="border-b border-slate-100">
            <td class="td"><Source :source="r.source" /> {{ r.name }}</td>
            <td class="td">{{ r.owner }}</td>
            <td class="td"><Outcome :outcome="r.outcome" /></td>
            <td class="td text-right tabular-nums">{{ money(r.monthly_cost_est) }}</td>
            <td class="td text-right text-xs text-slate-500">estimate only</td>
            <td class="td text-right"><RouterLink :to="`/resource/${encodeURIComponent(r.id)}`" class="text-xs text-sky-700 hover:underline">review / dispute</RouterLink></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
  <div v-else class="text-slate-500">Loading…</div>
</template>
