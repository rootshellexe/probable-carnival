async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`
    try {
      const j = await r.json()
      msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)
    } catch { /* not json */ }
    throw new Error(msg)
  }
  return r.json() as Promise<T>
}

export const api = {
  get: <T = any>(u: string) => req<T>('GET', u),
  post: <T = any>(u: string, b?: unknown) => req<T>('POST', u, b ?? {}),
  put: <T = any>(u: string, b: unknown) => req<T>('PUT', u, b),
}

export interface ResourceRow {
  id: string; source: 'live' | 'demo'; region: string; type: 'ec2' | 'rds' | 'ebs'; native_id: string
  name: string; state: string; size: string; tags: Record<string, string>; created_at: string | null
  monthly_cost_est: number; outcome: string; lifecycle_state: string; snooze_until: string | null
  exempt: boolean; owner: string | null; owner_confidence: number | null; verdict: string | null
  ai_confidence: number | null; link: string | null; link_status: string | null; blocked_by: string[]
  scenario: string; notification: string
}

export interface Scan {
  id: number; status: string; trigger: string; step: string; progress: number; sources: string[]
  warnings: string[]; summary: Record<string, any>; error: string | null; started_at: string; finished_at: string | null
}

export interface Claim { label: 'OBSERVED' | 'INFERRED' | 'AI_ASSESSED'; text: string; source: string }
