export interface SummaryData {
  total_recoverable_paise: number
  total_recoverable_inr: number
  total_findings: number
  detector_findings: number
  agent_findings: number
  agent_status: string
}

export interface LeakGroupItem {
  leak_type: string
  title: string
  count: number
  total_paise: number
  source: string
}

export interface EvidenceRowData {
  table: string
  primary_key: string
  primary_key_value: string
  columns: Record<string, unknown>
}

export interface FindingItem {
  finding_id: string
  leak_type: string
  title: string
  explanation: string
  amount_paise: number
  confidence: number
  evidence: EvidenceRowData[]
  sql: string
  recovery_action_type: string
  source: string
}

export interface FindingsPageData {
  total: number
  limit: number
  offset: number
  findings: FindingItem[]
}

export interface RejectedItem {
  title: string
  reason: string
  sql?: string
}

export interface RejectedData {
  rejected: RejectedItem[]
  agent_status: string
}

export interface RecoveryActionResponse {
  finding_id: string
  leak_type: string
  amount_paise: number
  amount_inr: number
  description: string
  mode: string
  short_url?: string
  note: string
  status: string
}

const API_BASE = (typeof globalThis !== 'undefined' && (globalThis as any).process?.env?.BACKEND_URL)
  ? (globalThis as any).process.env.BACKEND_URL.replace(/\/$/, '')
  : (typeof import.meta !== 'undefined' && (import.meta as any).env?.VITE_BACKEND_URL
    ? (import.meta as any).env.VITE_BACKEND_URL.replace(/\/$/, '')
    : '')

export async function fetchSummary(): Promise<SummaryData> {
  const res = await fetch(`${API_BASE}/api/summary`)
  if (!res.ok) throw new Error('Failed to load summary')
  return res.json()
}

export async function fetchGroups(source?: string): Promise<{ groups: LeakGroupItem[] }> {
  const path = source && source !== 'All' ? `/api/groups?source=${source.toLowerCase()}` : '/api/groups'
  const res = await fetch(`${API_BASE}${path}`)
  if (!res.ok) throw new Error('Failed to load groups')
  return res.json()
}

export async function fetchFindings(
  leakType?: string,
  source?: string,
  limit: number = 5,
  offset: number = 0
): Promise<FindingsPageData> {
  const params = new URLSearchParams()
  if (leakType) params.set('leak_type', leakType)
  if (source && source !== 'All') params.set('source', source.toLowerCase())
  params.set('limit', String(limit))
  params.set('offset', String(offset))
  
  const res = await fetch(`${API_BASE}/api/findings?${params.toString()}`)
  if (!res.ok) throw new Error('Failed to load findings')
  return res.json()
}

export async function fetchRejected(): Promise<RejectedData> {
  const res = await fetch(`${API_BASE}/api/rejected`)
  if (!res.ok) throw new Error('Failed to load rejected hypotheses')
  return res.json()
}

export async function fetchEval(): Promise<Record<string, any>> {
  const res = await fetch(`${API_BASE}/api/eval`)
  if (!res.ok) throw new Error('Failed to load evaluation results')
  return res.json()
}

export async function createRecoveryAction(findingId: string): Promise<RecoveryActionResponse> {
  const res = await fetch(`${API_BASE}/api/recovery/${findingId}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({})
  })
  if (!res.ok) throw new Error('Failed to create recovery action')
  return res.json()
}

export function formatINR(amountRupees: number): string {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amountRupees)
}
