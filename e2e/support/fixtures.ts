import { test as base, APIRequestContext } from '@playwright/test'

export interface SummaryResponse {
  total_recoverable_paise: number
  total_recoverable_inr: number
  total_findings: number
  detector_findings: number
  agent_findings: number
  agent_status: string
}

export interface LeakGroup {
  leak_type: string
  title: string
  count: number
  total_paise: number
  source: string
}

export interface GroupsResponse {
  groups: LeakGroup[]
}

export interface EvalMetric {
  precision: number
  recall: number
  f1: number
  rupee_recall: number
  amount_accuracy: number
  clean_fp_per_100k_rows: number
}

export interface EvalResponse {
  primary_seed: number
  seeds_evaluated: number[]
  mean_metrics: EvalMetric
  range: Record<string, { min: number; max: number }>
  per_leak_type: Record<string, {
    planted: number
    found: number
    true_positives: number
    false_positives: number
    false_negatives: number
    precision: number
    recall: number
  }>
  noisy_run: {
    precision: number
    recall: number
    rupee_recall: number
  }
}

export interface WorkerApiData {
  summary: SummaryResponse
  groups: GroupsResponse
  evalData: EvalResponse
}

type Fixtures = {
  apiClient: APIRequestContext
}

type WorkerFixtures = {
  apiData: WorkerApiData
}

export const test = base.extend<Fixtures, WorkerFixtures>({
  apiClient: async ({ request }, use) => {
    await use(request)
  },

  apiData: [
    async ({ playwright }, use) => {
      const baseURL = process.env.E2E_BASE_URL || 'http://127.0.0.1:4173'
      const apiContext = await playwright.request.newContext({
        baseURL
      })

      const [sumRes, grpRes, evalRes] = await Promise.all([
        apiContext.get('/api/summary'),
        apiContext.get('/api/groups'),
        apiContext.get('/api/eval')
      ])

      if (!sumRes.ok()) {
        throw new Error(`Failed to fetch /api/summary in test worker: ${sumRes.status()}`)
      }
      if (!grpRes.ok()) {
        throw new Error(`Failed to fetch /api/groups in test worker: ${grpRes.status()}`)
      }
      if (!evalRes.ok()) {
        throw new Error(`Failed to fetch /api/eval in test worker: ${evalRes.status()}`)
      }

      const summary = await sumRes.json()
      const groups = await grpRes.json()
      const evalData = await evalRes.json()

      await use({
        summary,
        groups,
        evalData
      })

      await apiContext.dispose()
    },
    { scope: 'worker' }
  ]
})

export { expect } from '@playwright/test'
