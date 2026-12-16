import { defineStore } from 'pinia'
import { api, type Scan } from './api'

export const useApp = defineStore('app', {
  state: () => ({
    status: null as null | {
      sources: string[]; regions: string[]; aws_configured: boolean; github: string
      llm: { provider: string; model: string }; rollout_phase: number; execution_enabled: boolean
    },
    actor: localStorage.getItem('cr_actor') || '',
    role: localStorage.getItem('cr_role') || 'developer',
    scan: null as Scan | null,
    tick: 0, // bumped whenever data may have changed
  }),
  actions: {
    async loadStatus() {
      this.status = await api.get('/api/status')
      const scans = await api.get<Scan[]>('/api/scans')
      this.scan = scans[0] ?? null
      if (this.scan && ['queued', 'running'].includes(this.scan.status)) this.poll(this.scan.id)
    },
    setActor(a: string, r: string) {
      this.actor = a
      this.role = r
      localStorage.setItem('cr_actor', a)
      localStorage.setItem('cr_role', r)
    },
    async runScan() {
      this.scan = await api.post<Scan>('/api/scans')
      this.poll(this.scan.id)
    },
    poll(id: number) {
      const step = async () => {
        this.scan = await api.get<Scan>(`/api/scans/${id}`)
        this.tick++
        if (['queued', 'running'].includes(this.scan.status)) setTimeout(step, 1200)
      }
      setTimeout(step, 800)
    },
  },
})
