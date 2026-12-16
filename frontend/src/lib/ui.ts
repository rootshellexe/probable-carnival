export const OUTCOME: Record<string, { label: string; cls: string; hint: string }> = {
  candidate: { label: 'Candidate', cls: 'bg-emerald-100 text-emerald-800 border-emerald-300', hint: 'Evidence + confidence + est. cost; owner notified' },
  insufficient: { label: 'Insufficient evidence', cls: 'bg-amber-100 text-amber-800 border-amber-300', hint: 'Escalated for human investigation' },
  excluded: { label: 'Excluded / protected', cls: 'bg-rose-100 text-rose-800 border-rose-300', hint: 'No action; logged to audit' },
  active: { label: 'In use', cls: 'bg-sky-100 text-sky-800 border-sky-300', hint: 'Evidence of current use' },
  kept: { label: 'Kept', cls: 'bg-slate-100 text-slate-700 border-slate-300', hint: 'Marked still required' },
  snoozed: { label: 'Snoozed', cls: 'bg-yellow-100 text-yellow-800 border-yellow-300', hint: 'Re-checked after the snooze period' },
  pending: { label: 'Pending', cls: 'bg-slate-100 text-slate-600 border-slate-300', hint: '' },
}

export const LABEL: Record<string, string> = {
  OBSERVED: 'bg-slate-800 text-white',
  INFERRED: 'bg-indigo-100 text-indigo-800',
  AI_ASSESSED: 'bg-violet-600 text-white',
}

export const AGENT: Record<string, string> = {
  infra_monitoring: 'Infrastructure Monitoring Agent',
  workflow_intel: 'Workflow Intelligence Agent',
  ownership_intel: 'Ownership Intelligence Agent',
  reasoning: 'AI Decision & Reasoning Agent',
  safety: 'Safety & Remediation Agent',
}

export const ROLES = [
  { id: 'developer', label: 'Developer / owner' },
  { id: 'platform_admin', label: 'Platform admin' },
  { id: 'finops', label: 'FinOps' },
  { id: 'security', label: 'Security' },
  { id: 'leadership', label: 'Eng. leadership' },
]

export const money = (n: number | null | undefined) => (n == null ? 'n/a' : `$${n.toFixed(2)}`)

export function ago(iso: string | null): string {
  if (!iso) return 'unknown'
  const t = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z').getTime()
  const h = (Date.now() - t) / 3.6e6
  if (h < 1) return `${Math.max(1, Math.round(h * 60))}m ago`
  if (h < 48) return `${Math.round(h)}h ago`
  return `${Math.round(h / 24)}d ago`
}
