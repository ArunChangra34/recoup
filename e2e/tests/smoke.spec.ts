import { test, expect } from '../support/fixtures'
import { formatINR } from '../support/format'

test.describe('Smoke tests', () => {
  test('page loads with no console errors, no failed network requests, correct header and hero revenue @smoke', async ({
    page,
    apiData,
  }) => {
    const consoleErrors: string[] = []
    const failedRequests: string[] = []

    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text())
      }
    })

    page.on('requestfailed', (req) => {
      failedRequests.push(`${req.method()} ${req.url()} failed: ${req.failure()?.errorText}`)
    })

    await page.goto('/')

    // Assert wordmark RECOUP in capitals
    const wordmark = page.getByText('RECOUP', { exact: true })
    await expect(wordmark).toBeVisible()

    // Assert the three navigation tabs exist
    await expect(page.getByRole('button', { name: 'Findings' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Evaluation' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Rejected' })).toBeVisible()

    // Assert recoverable revenue figure matches /api/summary formatted as INR
    const expectedINR = formatINR(apiData.summary.total_recoverable_inr)
    const heroRevenue = page.getByTestId('hero-revenue')
    await expect(heroRevenue).toHaveText(expectedINR)

    // Assert no console errors and no failed network requests
    expect(consoleErrors).toEqual([])
    expect(failedRequests).toEqual([])
  })
})
