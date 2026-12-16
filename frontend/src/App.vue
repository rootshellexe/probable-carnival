<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useApp } from './lib/store'
import { ROLES } from './lib/ui'

const app = useApp()
const actor = ref(app.actor)
const role = ref(app.role)
const save = () => app.setActor(actor.value.trim(), role.value)
onMounted(() => app.loadStatus())
</script>

<template>
  <header class="border-b border-slate-200 bg-white">
    <div class="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
      <RouterLink to="/" class="text-lg font-bold tracking-tight">CloudReaper</RouterLink>
      <nav class="flex gap-1 text-sm">
        <RouterLink v-for="l in [['/', 'Findings'], ['/setup', 'Setup & scan'], ['/reports', 'Reports'], ['/audit', 'Audit log']]"
          :key="l[0]" :to="l[0]" class="rounded px-2.5 py-1 text-slate-600 hover:bg-slate-100"
          active-class="!bg-slate-900 !text-white" :exact-active-class="l[0] === '/' ? '!bg-slate-900 !text-white' : ''">
          {{ l[1] }}</RouterLink>
      </nav>
      <div class="ml-auto flex items-center gap-2 text-sm">
        <span class="text-slate-500">You:</span>
        <input v-model="actor" @change="save" placeholder="your name" class="input w-28" />
        <select v-model="role" @change="save" class="input">
          <option v-for="r in ROLES" :key="r.id" :value="r.id">{{ r.label }}</option>
        </select>
      </div>
    </div>
    <div v-if="app.status" class="border-t border-slate-100 bg-slate-50">
      <div class="mx-auto flex max-w-7xl flex-wrap items-center gap-2 px-4 py-1.5 text-xs">
        <span v-if="app.status.sources.includes('live_aws')" class="rounded bg-emerald-600 px-2 py-0.5 font-semibold text-white">
          LIVE AWS · {{ app.status.regions.join(', ') }} · read-only</span>
        <span v-if="app.status.sources.includes('demo')" class="rounded bg-amber-500 px-2 py-0.5 font-semibold text-white">
          SIMULATED demo scenarios included (labelled per resource)</span>
        <span class="rounded px-2 py-0.5 font-semibold"
          :class="app.status.llm.provider === 'gemini' ? 'bg-violet-600 text-white' : 'bg-slate-300 text-slate-800'">
          AI: {{ app.status.llm.provider === 'gemini' ? app.status.llm.model : 'offline stand-in (no Gemini key)' }}</span>
        <span class="rounded bg-rose-100 px-2 py-0.5 font-semibold text-rose-800">
          Pilot phase {{ app.status.rollout_phase }} · deletion disabled</span>
        <span class="text-slate-500">Costs shown are estimates, not billed amounts.</span>
      </div>
    </div>
  </header>
  <div v-if="!app.actor" class="mx-auto mt-3 max-w-7xl px-4">
    <div class="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
      Enter your name and role at the top right. Every decision is recorded against them.
    </div>
  </div>
  <main class="mx-auto max-w-7xl px-4 py-5">
    <RouterView />
  </main>
</template>
