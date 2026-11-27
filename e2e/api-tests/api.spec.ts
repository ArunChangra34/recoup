import { test, expect } from '@playwright/test'
import Ajv from 'ajv'

function makeStrict(schema: any): any {
  if (!schema || typeof schema !== 'object') return schema
  const res = Array.isArray(schema) ? [...schema] : { ...schema }
  if (res.type === 'object' && res.properties) {
    res.additionalProperties = false
    res.required = Object.keys(res.properties)
  }
  for (const k of Object.keys(res)) {
    if (typeof res[k] === 'object') {
      res[k] = makeStrict(res[k])
    }
  }
  return res
}

test.describe('API Schema Validation (Ajv)', () => {
  test('validates every GET endpoint response against its OpenAPI schema with zero extra or missing fields', async ({
    request,
  }) => {
    // 1. Fetch /openapi.json from the running API
    const openapiRes = await request.get('/openapi.json')
    expect(openapiRes.ok()).toBeTruthy()
    const openapi = await openapiRes.json()

    const ajv = new Ajv({ allErrors: true, strict: false })

    // Register all component schemas strictly
    const schemas = openapi.components?.schemas || {}
    for (const [name, s] of Object.entries(schemas)) {
      ajv.addSchema(makeStrict(s), '#/components/schemas/' + name)
    }

    // List of GET endpoints to test
    const endpoints = [
      { path: '/api/health', schemaName: 'HealthResponse' },
      { path: '/api/summary', schemaName: 'SummaryResponse' },
      { path: '/api/groups', schemaName: 'GroupsResponse' },
      { path: '/api/findings?limit=10&offset=0', schemaName: 'FindingsPage' },
      { path: '/api/rejected', schemaName: 'RejectedResponse' },
      { path: '/api/eval', schemaName: 'EvalResponse' },
    ]

    for (const ep of endpoints) {
      const res = await request.get(ep.path)
      expect(res.status(), `GET ${ep.path} should return 200`).toBe(200)
      const data = await res.json()

      const validate = ajv.getSchema('#/components/schemas/' + ep.schemaName)
      expect(validate, `Schema for ${ep.schemaName} must exist`).toBeDefined()

      const isValid = validate!(data)
      if (!isValid) {
        console.error(`Validation errors for ${ep.path}:`, validate!.errors)
      }
      expect(isValid, `Response from ${ep.path} failed OpenAPI schema validation: ${JSON.stringify(validate!.errors)}`).toBe(true)

      // Assert that injecting an unexpected extra property triggers a schema failure
      const corruptedData = { ...data, __injected_extra_field__: 999 }
      const isCorruptedValid = validate!(corruptedData)
      expect(isCorruptedValid).toBe(false)
    }
  })
})

test.describe('API Money Invariants', () => {
  test('money invariants hold across summary, groups, and paginated findings', async ({ request }) => {
    // Fetch summary
    const sumRes = await request.get('/api/summary')
    expect(sumRes.ok()).toBeTruthy()
    const summary = await sumRes.json()

    // Fetch groups
    const grpRes = await request.get('/api/groups')
    expect(grpRes.ok()).toBeTruthy()
    const groupsData = await grpRes.json()
    const groups = groupsData.groups

    // 1. Every amount_paise is an integer greater than 0
    expect(summary.total_recoverable_paise).toBeGreaterThan(0)
    expect(Number.isInteger(summary.total_recoverable_paise)).toBe(true)

    for (const g of groups) {
      expect(Number.isInteger(g.total_paise)).toBe(true)
      expect(g.total_paise).toBeGreaterThan(0)
    }

    // 2. Sum of /api/groups total_paise equals /api/summary total_paise
    const sumGroupPaise = groups.reduce((acc: number, g: any) => acc + g.total_paise, 0)
    expect(sumGroupPaise).toBe(summary.total_recoverable_paise)

    // 3. Paginate through all findings and verify sum
    let allFindings: any[] = []
    let offset = 0
    const limit = 50
    let total = 0

    do {
      const fRes = await request.get(`/api/findings?limit=${limit}&offset=${offset}`)
      expect(fRes.ok()).toBeTruthy()
      const fPage = await fRes.json()
      total = fPage.total
      allFindings = allFindings.concat(fPage.findings)
      offset += limit
    } while (allFindings.length < total)

    expect(allFindings.length).toBe(total)

    // Sum over all paginated findings equals summary total_paise
    const sumFindingsPaise = allFindings.reduce((acc: number, f: any) => acc + f.amount_paise, 0)
    expect(sumFindingsPaise).toBe(summary.total_recoverable_paise)

    // 4. Every finding has non-empty sql, >= 1 evidence row, valid primary_key_value
    for (const f of allFindings) {
      expect(typeof f.sql).toBe('string')
      expect(f.sql.trim().length).toBeGreaterThan(0)
      expect(Array.isArray(f.evidence)).toBe(true)
      expect(f.evidence.length).toBeGreaterThanOrEqual(1)

      const firstEv = f.evidence[0]
      expect(firstEv.primary_key_value).toBeDefined()
      expect(firstEv.primary_key_value).not.toBeNull()
      expect(String(firstEv.primary_key_value).trim().length).toBeGreaterThan(0)
    }
  })
})

test.describe('API Negative Cases and Edge Behavior', () => {
  test('unknown finding_id returns 404 with JSON error body', async ({ request }) => {
    const res = await request.post('/api/recovery/nonexistent_id_404', { data: {} })
    expect(res.status()).toBe(404)
    const body = await res.json()
    expect(body).toHaveProperty('detail')
    expect(body.detail).toContain('not found')
  })

  test('limit above 200 returns 422 validation error', async ({ request }) => {
    const res = await request.get('/api/findings?limit=201')
    expect(res.status()).toBe(422)
    const body = await res.json()
    expect(body).toHaveProperty('detail')
  })

  test('negative offset returns 422 validation error', async ({ request }) => {
    const res = await request.get('/api/findings?offset=-5')
    expect(res.status()).toBe(422)
    const body = await res.json()
    expect(body).toHaveProperty('detail')
  })

  test('wrong HTTP method on GET endpoint returns 405 Method Not Allowed', async ({ request }) => {
    const res = await request.post('/api/summary', { data: {} })
    expect(res.status()).toBe(405)
  })

  test('POST /api/recovery with tampered amount_paise in body ignores tampered value', async ({ request }) => {
    // Get a valid finding
    const fRes = await request.get('/api/findings?limit=1')
    const fData = await fRes.json()
    const finding = fData.findings[0]

    // Send tampered amount: 1 paisa (₹0.01) instead of actual finding amount
    const tamperedPayload = {
      amount_paise: 1,
      amount: 1,
      amount_inr: 0.01,
      description: 'Hacked amount',
    }
    const recRes = await request.post(`/api/recovery/${finding.finding_id}`, {
      data: tamperedPayload,
    })
    expect(recRes.ok()).toBeTruthy()
    const recData = await recRes.json()

    // Assert response amount strictly equals the finding's own amount on record
    expect(recData.amount_paise).toBe(finding.amount_paise)
    expect(recData.amount_inr).toBe(roundInr(finding.amount_paise / 100))
  })

  test('request from disallowed Origin gets no CORS allow header', async ({ request }) => {
    const res = await request.get('/api/health', {
      headers: {
        Origin: 'https://malicious-disallowed-site.example.com',
      },
    })
    expect(res.ok()).toBeTruthy()
    const allowOrigin = res.headers()['access-control-allow-origin']
    expect(allowOrigin).not.toBe('https://malicious-disallowed-site.example.com')
  })
})

test.describe('API Resilience', () => {
  test('API returns 200 on all endpoints when agent is operational or in fallback', async ({ request }) => {
    const endpoints = ['/api/health', '/api/summary', '/api/groups', '/api/findings', '/api/rejected', '/api/eval']
    for (const ep of endpoints) {
      const res = await request.get(ep)
      expect(res.status(), `Endpoint ${ep} returned unexpected status`).toBe(200)
    }
  })
})

function roundInr(num: number): number {
  return Math.round(num * 100) / 100
}
