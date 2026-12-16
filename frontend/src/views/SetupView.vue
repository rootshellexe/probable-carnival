<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../lib/api'
import { useApp } from '../lib/store'
import ScanBar from '../components/ScanBar.vue'

const app = useApp()
const probe = ref<any>(null)
const scope = ref<any>(null)
const saved = ref('')
const error = ref('')
const probing = ref(false)
const scans = ref<any[]>([])

async function loadProbe(refresh = false) {
  probing.value = true
  try { probe.value = await api.get(`/api/setup/probe${refresh ? '?refresh=true' : ''}`) }
  catch (e: any) { error.value = e.message } finally { probing.value = false }
}
async function load() {
  scope.value = await api.get('/api/scope')
  scans.value = await api.get('/api/scans')
}
onMounted(() => { load(); loadProbe() })

const csv = (v: string[]) => v.join(', ')
const parse = (s: string) => s.split(',').map(x => x.trim()).filter(Boolean)
const tagKeys = ref(''), envVals = ref('')
async function save() {
  error.value = ''; saved.value = ''
  try {
    scope.value = await api.put('/api/scope', {
      resource_types: scope.value.resource_types,
      data_sources: scope.value.data_sources,
      protected_tag_keys: tagKeys.value ? parse(tagKeys.value) : scope.value.protected_tag_keys,
      protected_env_values: envVals.value ? parse(envVals.value) : scope.value.protected_env_values,
      min_age_hours: Number(scope.value.min_age_hours),
      owner_confidence_threshold: Number(scope.value.owner_confidence_threshold),
    })
    tagKeys.value = ''; envVals.value = ''
    saved.value = 'Saved. Run a scan to apply.'
    await app.loadStatus()
  } catch (e: any) { error.value = e.message }
}
function toggle(list: string[], v: string) {
  const i = list.indexOf(v); i >= 0 ? list.splice(i, 1) : list.push(v)
}
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold">Set up the pilot and scan</h1>
      <p class="text-sm text-slate-600">Read-only access, a narrow scope, then the first scan. Nothing here can change your infrastructure.</p>
    </div>

    <div class="grid gap-4 lg:grid-cols-3">
      <!-- AWS -->
      <div class="card lg:col-span-2">
        <div class="h2 flex items-center">1 · Cloud account (AWS, read-only)
          <button class="btn ml-auto !py-0.5 text-xs normal-case" :disabled="probing" @click="loadProbe(true)">{{ probing ? 'Checking…' : 'Re-check access' }}</button></div>
        <div v-if="!probe" class="text-sm text-slate-500">Checking access…</div>
        <template v-else-if="probe.aws.configured">
          <div v-if="probe.aws.identity" class="text-sm">Connected as <code class="text-xs">{{ probe.aws.identity.arn }}</code>
            · region <b>{{ probe.aws.region }}</b></div>
          <div v-else class="text-sm text-rose-700">Credentials rejected. Check AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY in .env.</div>
          <table class="mt-2 w-full">
            <tbody>
              <tr v-for="c in probe.aws.checks" :key="c.check" class="border-b border-slate-100">
                <td class="td w-6 font-bold" :class="c.ok ? 'text-emerald-600' : 'text-rose-600'">{{ c.ok ? '✓' : '✗' }}</td>
                <td class="td font-mono text-xs">{{ c.check }}</td>
                <td class="td text-xs text-slate-600">{{ c.ok ? 'allowed' : c.detail }}
                  <span v-if="!c.ok && c.check.startsWith('cloudtrail')" class="text-amber-800"> → creator unknown; owner from tags / Git only</span>
                  <span v-if="!c.ok && c.check.startsWith('ce:')" class="text-amber-800"> → costs are estimates only</span>
                  <span v-if="!c.ok && c.check.startsWith('rds')" class="text-amber-800"> → RDS not scanned</span></td>
              </tr>
            </tbody>
          </table>
          <p class="mt-2 text-xs text-slate-500">CloudReaper only makes describe/list/get calls; a guard in code refuses anything else.
            Your key has more access than this needs. A read-only policy is in docs/iam-readonly-policy.json.</p>
        </template>
        <div v-else class="text-sm text-slate-600">No AWS keys in .env. Live scanning is off; demo data still works.</div>
      </div>

      <div class="space-y-4">
        <div class="card">
          <div class="h2">2 · Git / CI</div>
          <div v-if="probe" class="text-sm">
            <template v-if="probe.github.mode === 'live'">Reading {{ probe.github.repos.join(', ') }}
              <span v-if="!probe.github.token" class="text-amber-800">(no token: public repos only, low rate limit)</span></template>
            <template v-else>Using <b>simulated</b> repos (acme/api, acme/web, acme/orders). Set GITHUB_TOKEN and GITHUB_REPOS in .env to read real ones.</template>
          </div>
        </div>
        <div class="card">
          <div class="h2">3 · AI reasoning</div>
          <div v-if="probe" class="text-sm">
            <b>{{ probe.llm.provider === 'gemini' ? 'Gemini' : 'Offline stand-in' }}</b> · {{ probe.llm.model }}
            <div v-if="probe.llm.note" class="mt-1 text-amber-800">{{ probe.llm.note }} Add GEMINI_API_KEY to .env and restart.</div>
          </div>
        </div>
      </div>
    </div>

    <!-- scope -->
    <div v-if="scope" class="card">
      <div class="h2">4 · Scope and exclusions</div>
      <div class="grid gap-4 md:grid-cols-3">
        <div>
          <div class="mb-1 text-sm font-medium">Data sources</div>
          <label class="mr-3 text-sm"><input type="checkbox" :checked="scope.data_sources.includes('live_aws')" @change="toggle(scope.data_sources, 'live_aws')" /> Live AWS</label>
          <label class="text-sm"><input type="checkbox" :checked="scope.data_sources.includes('demo')" @change="toggle(scope.data_sources, 'demo')" /> Simulated scenarios</label>
          <div class="mb-1 mt-3 text-sm font-medium">Resource types</div>
          <label v-for="t in ['ec2', 'rds', 'ebs']" :key="t" class="mr-3 text-sm">
            <input type="checkbox" :checked="scope.resource_types.includes(t)" @change="toggle(scope.resource_types, t)" /> {{ t.toUpperCase() }}</label>
          <div class="mt-1 text-xs text-slate-500">EBS: unattached volumes only.</div>
        </div>
        <div>
          <div class="mb-1 text-sm font-medium">Protected tag keys</div>
          <input v-model="tagKeys" :placeholder="csv(scope.protected_tag_keys)" class="input w-full" />
          <div class="mb-1 mt-3 text-sm font-medium">Protected env values (env=…)</div>
          <input v-model="envVals" :placeholder="csv(scope.protected_env_values)" class="input w-full" />
          <div class="mt-1 text-xs text-slate-500">Matching resources are always excluded, whatever the AI says.</div>
        </div>
        <div>
          <div class="mb-1 text-sm font-medium">Minimum age (hours)</div>
          <input v-model="scope.min_age_hours" type="number" min="0" class="input w-28" />
          <div class="mb-1 mt-3 text-sm font-medium">Owner confidence needed to approve</div>
          <input v-model="scope.owner_confidence_threshold" type="number" min="0" max="1" step="0.05" class="input w-28" />
        </div>
      </div>
      <div class="mt-3 flex items-center gap-3">
        <button class="btn btn-primary" @click="save">Save scope</button>
        <span class="text-sm text-emerald-700">{{ saved }}</span><span class="text-sm text-rose-700">{{ error }}</span>
        <span v-if="!scope.data_sources.includes('demo')" class="text-xs text-slate-500">Tip: with only live data you will see just your own resources.</span>
      </div>
    </div>

    <div>
      <div class="h2">5 · Validate and run</div>
      <ScanBar />
    </div>

    <div class="card">
      <div class="h2">Recent scans</div>
      <table class="w-full">
        <thead><tr><th class="th">#</th><th class="th">Trigger</th><th class="th">Status</th><th class="th">Result</th><th class="th">AI</th><th class="th">Started</th></tr></thead>
        <tbody>
          <tr v-for="s in scans" :key="s.id" class="border-b border-slate-100">
            <td class="td">{{ s.id }}</td><td class="td">{{ s.trigger }}</td>
            <td class="td" :class="s.status === 'failed' ? 'text-rose-700' : ''">{{ s.status }}<div v-if="s.error" class="text-xs">{{ s.error }}</div></td>
            <td class="td text-xs">{{ s.summary.resources ?? '' }} <span v-for="(n, k) in s.summary.outcomes || {}" :key="k" class="mr-1">{{ k }}: {{ n }}</span></td>
            <td class="td text-xs">{{ s.summary.llm }}</td>
            <td class="td text-xs">{{ new Date(s.started_at + (s.started_at.includes('+') ? '' : 'Z')).toLocaleString() }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
