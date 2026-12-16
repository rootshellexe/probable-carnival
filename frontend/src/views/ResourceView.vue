<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, type Claim } from '../lib/api'
import { useApp } from '../lib/store'
import { AGENT, LABEL, ago, money } from '../lib/ui'
import Outcome from '../components/Outcome.vue'
import Source from '../components/Source.vue'

const props = defineProps<{ id: string }>()
const app = useApp()
const d = ref<any>(null)
const error = ref('')
const busy = ref(false)
const result = ref<any>(null)
const snoozeDays = ref(7)
const newOwner = ref('')
const note = ref('')
const confirming = ref(false)
const showTrace = ref(true)

async function load() {
  try { d.value = await api.get(`/api/resources/${encodeURIComponent(props.id)}`); error.value = '' }
  catch (e: any) { error.value = e.message }
}
onMounted(load)
watch(() => app.tick, load)
watch(() => props.id, load)

const r = computed(() => d.value?.resource)
const f = computed(() => d.value?.finding)
const claims = computed(() => {
  const all: Claim[] = (d.value?.trace ?? []).filter((t: any) => t.resource_level)
    .flatMap((t: any) => t.claims).filter((c: Claim) => c.source !== 'policy (pre_review)') // shown in the checks card
  return {
    OBSERVED: all.filter(c => c.label === 'OBSERVED'),
    INFERRED: all.filter(c => c.label === 'INFERRED'),
    AI_ASSESSED: all.filter(c => c.label === 'AI_ASSESSED'),
  }
})
const missing = computed<string[]>(() => [...new Set<string>((d.value?.trace ?? []).filter((t: any) => t.resource_level).flatMap((t: any) => t.missing))])
const chain = computed(() => {
  if (!f.value) return []
  const L = f.value.links, o = f.value.owner, obs = f.value.observed
  return [
    { k: 'Repository', v: L.repo || 'not found', label: L.repo ? 'INFERRED' : null, sub: L.repo ? `link score ${L.score}` : '' },
    { k: 'Pull request', v: L.pr ? `${L.pr.ref}` : 'not found', label: L.pr ? 'OBSERVED' : null,
      sub: L.pr ? `${L.pr.state}${L.pr.closed_ago ? ' ' + L.pr.closed_ago + ' ago' : ''} · ${L.pr.author}` : '' },
    { k: 'CI / CD', v: L.runs?.length ? `${L.runs.length} run(s)` : 'none found', label: L.runs?.length ? 'OBSERVED' : null,
      sub: (L.runs ?? []).map((x: any) => `${x.name}: ${x.conclusion || x.status}`).join(', ') },
    { k: 'Resource', v: obs.name, label: 'OBSERVED', sub: `${obs.type.toUpperCase()} ${obs.state}` },
    { k: 'Likely owner', v: o.owner, label: ['user_correction', 'owner_tag', 'team_tag'].includes(o.source) ? 'OBSERVED' : 'INFERRED',
      sub: `${o.source.replace(/_/g, ' ')} · ${o.confidence}` },
    { k: 'Est. cost', v: `${money(obs.monthly_cost_est)}/mo`, label: 'INFERRED', sub: 'estimate, not billed' },
    { k: 'Lifecycle', v: r.value.lifecycle_state.replace(/_/g, ' '), label: 'INFERRED', sub: f.value.outcome },
  ]
})
const plan = computed(() => {
  if (!r.value) return ''
  const x = r.value
  if (x.type === 'ec2') return `ec2:TerminateInstances(InstanceIds=['${x.native_id}'])`
  if (x.type === 'rds') return `rds:DeleteDBInstance('${x.native_id}', final snapshot '${x.native_id}-final')`
  return `ec2:CreateSnapshot + ec2:DeleteVolume('${x.native_id}')`
})

async function act(action: string, extra: Record<string, unknown> = {}) {
  if (!app.actor) { error.value = 'Enter your name at the top right first.'; return }
  busy.value = true; result.value = null
  try {
    result.value = await api.post(`/api/resources/${encodeURIComponent(props.id)}/actions`,
      { action, actor: app.actor, role: app.role, note: note.value, ...extra })
    if (result.value.scan_id) app.poll(result.value.scan_id)
    note.value = ''
    await load()
  } catch (e: any) { error.value = e.message } finally { busy.value = false; confirming.value = false }
}
</script>

<template>
  <div v-if="error && !d" class="card text-rose-700">{{ error }}</div>
  <div v-else-if="d" class="space-y-4">
    <RouterLink to="/" class="text-sm text-slate-500 hover:underline">← Findings</RouterLink>

    <!-- header -->
    <div class="card flex flex-wrap items-start gap-4">
      <div class="flex-1">
        <div class="flex flex-wrap items-center gap-2">
          <Source :source="r.source" /><h1 class="text-xl font-bold">{{ r.name }}</h1><Outcome :outcome="r.outcome" />
          <span class="rounded bg-slate-100 px-2 py-0.5 text-xs">lifecycle: {{ r.lifecycle_state.replace(/_/g, ' ') }}</span>
        </div>
        <div class="mt-1 text-sm text-slate-500">{{ r.type.toUpperCase() }} {{ r.native_id }} · {{ r.size }} · {{ r.state }}
          · {{ r.source === 'live' ? r.region : 'simulated' }} · created {{ ago(r.created_at) }}</div>
        <div v-if="r.scenario" class="mt-2 text-xs text-amber-800">Demo scenario: {{ r.scenario }}</div>
        <div v-if="r.snooze_until && r.outcome === 'snoozed'" class="mt-1 text-xs text-slate-600">Snoozed until {{ new Date(r.snooze_until).toLocaleDateString() }}</div>
      </div>
      <div class="text-right">
        <div class="text-2xl font-bold tabular-nums">{{ money(r.monthly_cost_est) }}</div>
        <div class="text-xs text-slate-500">estimated / month</div>
      </div>
    </div>

    <!-- contextual notification -->
    <div v-if="f?.notification" class="card border-l-4 border-l-sky-500">
      <div class="h2">Contextual notification sent to likely owner</div>
      <p class="text-sm leading-relaxed">{{ f.notification }}</p>
    </div>

    <!-- evidence chain -->
    <div v-if="f" class="card">
      <div class="h2">Evidence chain</div>
      <div class="flex flex-wrap items-stretch gap-1">
        <template v-for="(c, i) in chain" :key="c.k">
          <div class="min-w-32 flex-1 rounded-md border p-2" :class="c.label ? 'border-slate-200' : 'border-dashed border-slate-300 bg-slate-50'">
            <div class="flex items-center justify-between gap-1 text-[11px] font-semibold uppercase text-slate-500">{{ c.k }}
              <span v-if="c.label" class="rounded px-1 text-[9px] font-bold" :class="LABEL[c.label]">{{ c.label }}</span></div>
            <div class="mt-0.5 text-sm font-medium" :class="c.label ? '' : 'text-slate-400'">{{ c.v }}</div>
            <div class="text-[11px] text-slate-500">{{ c.sub }}</div>
          </div>
          <div v-if="i < chain.length - 1" class="self-center text-slate-400">→</div>
        </template>
      </div>
      <div v-if="f.links.signals?.length" class="mt-2 text-xs text-slate-500">Link signals:
        <span v-for="s in f.links.signals" :key="s.signal" class="mr-2">{{ s.detail }} (+{{ s.weight }})</span></div>
      <div v-if="f.links.dependency_uncertain" class="mt-1 text-xs font-semibold text-amber-800">
        Referenced by more than one repository: {{ f.links.repos.join(', ') }}</div>
    </div>

    <div class="grid gap-4 lg:grid-cols-3">
      <!-- AI -->
      <div v-if="f" class="card lg:col-span-1">
        <div class="h2 flex items-center gap-2">AI assessment
          <span class="rounded px-1.5 text-[9px] font-bold" :class="LABEL.AI_ASSESSED">AI_ASSESSED</span></div>
        <div class="text-lg font-semibold text-violet-700">{{ f.assessment.verdict.replace(/_/g, ' ') }}</div>
        <div class="text-xs text-slate-500">confidence {{ f.assessment.confidence.toFixed(2) }} (model's own estimate, uncalibrated) ·
          next step: {{ f.assessment.next_step.replace(/_/g, ' ') }}</div>
        <p class="mt-2 text-sm">{{ f.assessment.rationale }}</p>
        <div v-if="f.assessment.conflicts.length" class="mt-2 text-sm"><b>Conflicts:</b>
          <ul class="list-disc pl-5"><li v-for="c in f.assessment.conflicts" :key="c">{{ c }}</li></ul></div>
        <div class="mt-3 text-[11px] text-slate-500">{{ f.assessment.meta.provider }} · {{ f.assessment.meta.model }}
          <span v-if="f.assessment.meta.cached"> · cached</span>
          <span v-if="f.assessment.meta.fallback" class="text-rose-700"> · fallback: {{ f.assessment.meta.error }}</span></div>
        <div class="mt-1 text-[11px] text-slate-500">Advice only. The policy checks decide.</div>
      </div>

      <!-- policy -->
      <div v-if="f" class="card">
        <div class="h2">Safety checks (deterministic, pre-review)</div>
        <ul class="space-y-1.5 text-sm">
          <li v-for="c in f.policy.checks" :key="c.id" class="flex gap-2">
            <span :class="c.passed ? 'text-emerald-600' : 'text-rose-600'" class="font-bold">{{ c.passed ? '✓' : '✗' }}</span>
            <span><span class="font-medium">{{ c.label }}</span> <span class="text-xs text-slate-500">— {{ c.reason }}</span></span>
          </li>
        </ul>
        <div class="mt-3 text-[11px] text-slate-500">Approval re-runs these plus owner confidence, fresh state, approver authority and explicit confirmation.</div>
      </div>

      <!-- decide -->
      <div class="card">
        <div class="h2">Your decision</div>
        <div v-if="!app.actor" class="mb-2 text-sm text-amber-800">Enter your name at the top right to act.</div>
        <textarea v-model="note" rows="2" placeholder="Optional note for the audit log" class="input mb-2 w-full"></textarea>
        <div class="grid gap-2">
          <button class="btn justify-center" :disabled="busy || !app.actor" @click="act('keep')">Keep — still required</button>
          <div class="flex gap-2">
            <button class="btn flex-1 justify-center" :disabled="busy || !app.actor" @click="act('snooze', { snooze_days: snoozeDays })">Snooze</button>
            <select v-model.number="snoozeDays" class="input"><option :value="1">1 day</option><option :value="7">7 days</option><option :value="30">30 days</option></select>
          </div>
          <div class="flex gap-2">
            <input v-model="newOwner" placeholder="correct owner (optional)" class="input flex-1" />
            <button class="btn" :disabled="busy || !app.actor" @click="act('clarify', newOwner ? { owner: newOwner } : {})">Unsure / re-analyse</button>
          </div>
          <button class="btn justify-center" :disabled="busy || !app.actor" @click="act('flag_false_positive')">Flag as false positive</button>
          <button class="btn btn-danger justify-center" :disabled="busy || !app.actor" @click="confirming = true">Approve action…</button>
        </div>
        <div v-if="result" class="mt-3 rounded-md border p-2 text-sm"
          :class="result.result === 'blocked' ? 'border-rose-300 bg-rose-50 text-rose-900' : 'border-emerald-300 bg-emerald-50 text-emerald-900'">
          {{ result.message }}</div>
        <div v-if="error && d" class="mt-2 text-sm text-rose-700">{{ error }}</div>
      </div>
    </div>

    <!-- final confirm -->
    <div v-if="confirming" class="fixed inset-0 z-10 flex items-center justify-center bg-slate-900/50 p-4">
      <div class="card max-w-lg">
        <div class="text-lg font-bold">Final confirm: approve for this resource only</div>
        <p class="mt-2 text-sm">You are approving remediation of <b>{{ r.name }}</b> ({{ r.native_id }}).</p>
        <div class="mt-2 rounded bg-slate-100 p-2 font-mono text-xs">Planned call: {{ plan }}</div>
        <p class="mt-2 text-sm">CloudReaper will first re-check the resource's current state, your authority (owner or platform admin),
          and every safety check. <b>Pilot phase {{ app.status?.rollout_phase }}: nothing will be executed.</b> The approval and the planned call are recorded.</p>
        <div class="mt-4 flex justify-end gap-2">
          <button class="btn" @click="act('cancel')">Cancel (no change)</button>
          <button class="btn btn-danger" :disabled="busy" @click="act('approve', { confirm: true })">Confirm approval</button>
        </div>
      </div>
    </div>

    <!-- claims -->
    <div class="grid gap-4 lg:grid-cols-3">
      <div v-for="(list, lbl) in claims" :key="lbl" class="card">
        <div class="h2 flex items-center gap-2"><span class="rounded px-1.5 text-[9px] font-bold" :class="LABEL[lbl]">{{ lbl }}</span>
          {{ lbl === 'OBSERVED' ? 'facts read from systems' : lbl === 'INFERRED' ? 'deterministic inferences' : 'model judgement' }}</div>
        <ul class="space-y-1 text-sm">
          <li v-for="(c, i) in list" :key="i">{{ c.text }} <span class="text-[11px] text-slate-400">· {{ c.source }}</span></li>
        </ul>
      </div>
    </div>
    <div v-if="missing.length" class="card border-l-4 border-l-amber-400">
      <div class="h2">What could not be verified</div>
      <ul class="list-disc pl-5 text-sm"><li v-for="m in missing" :key="m">{{ m }}</li></ul>
    </div>

    <!-- trace -->
    <div class="card">
      <div class="h2 flex cursor-pointer items-center gap-2" @click="showTrace = !showTrace">Agent execution trace
        <span class="text-xs normal-case text-slate-400">scan #{{ f?.scan_id }} · {{ showTrace ? 'hide' : 'show' }}</span></div>
      <ol v-if="showTrace" class="relative ml-2 border-l border-slate-200">
        <li v-for="t in d.trace" :key="t.seq" class="mb-3 ml-4">
          <span class="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full"
            :class="t.status === 'ok' ? (t.agent === 'reasoning' ? 'bg-violet-500' : t.agent === 'safety' ? 'bg-rose-500' : 'bg-slate-400') : 'bg-amber-500'"></span>
          <div class="text-sm"><b>{{ AGENT[t.agent] || t.agent }}</b>
            <span class="text-xs text-slate-500"> · {{ t.duration_ms }} ms · {{ t.status }}</span></div>
          <div class="text-sm text-slate-600">{{ t.summary }}</div>
        </li>
      </ol>
    </div>

    <!-- history -->
    <div class="card">
      <div class="h2">Decisions on this resource</div>
      <table v-if="d.actions.length" class="w-full">
        <tbody>
          <tr v-for="a in d.actions" :key="a.id" class="border-b border-slate-100">
            <td class="td whitespace-nowrap text-xs text-slate-500">{{ ago(a.at) }}</td>
            <td class="td"><b>{{ a.action.replace(/_/g, ' ') }}</b> by {{ a.actor }} <span class="text-xs text-slate-500">({{ a.role }})</span></td>
            <td class="td text-sm">{{ a.detail?.message || a.note }}<div v-if="a.note && a.detail?.message" class="text-xs text-slate-500">“{{ a.note }}”</div></td>
          </tr>
        </tbody>
      </table>
      <div v-else class="text-sm text-slate-500">No decisions yet.</div>
    </div>
  </div>
  <div v-else class="text-slate-500">Loading…</div>
</template>
