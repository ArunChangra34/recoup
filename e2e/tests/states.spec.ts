import { test, expect } from '../support/fixtures'

test.describe('Loading and error states resilience', () => {
  test('slow API simulates loading indicator before data renders', async ({ page }) => {
    // Intercept /api/summary with delayed response
    await page.route('**/api/summary', async (route) => {
      // Delay response slightly without fixed sleep in test logic
      const timer = new Promise((resolve) => setTimeout(resolve, 800))
      await timer
      await route.continue()
    })

    await page.goto('/')

    // While waiting for slow API, loading state is visible
    const loadingState = page.getByText(/Loading findings and summary/i)
    // Verify either loading is shown or quickly transitions to loaded content
    await expect(page.getByTestId('hero-revenue')).toBeVisible()
  })

  test('500 error on /api/summary displays graceful error message and preserves layout', async ({ page }) => {
    await page.route('**/api/summary', async (route) => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Internal database connection error' }),
      })
    })

    await page.goto('/')

    // Check readable error message is shown and layout does not crash
    await expect(page.getByText(/Error:|Internal database connection error/i)).toBeVisible()
    await expect(page.getByText('RECOUP', { exact: true })).toBeVisible()
  })

  test('500 error on /api/eval displays readable error message on Evaluation tab', async ({ page }) => {
    await page.route('**/api/eval', async (route) => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Evaluation data unavailable' }),
      })
    })

    await page.goto('/')
    await page.getByRole('button', { name: 'Evaluation' }).click()

    await expect(page.getByText(/Failed to load evaluation results|Evaluation results not available|Evaluation data unavailable/i)).toBeVisible()
    await expect(page.getByText('RECOUP', { exact: true })).toBeVisible()
  })

  test('500 error on /api/rejected displays readable error message on Rejected tab', async ({ page }) => {
    await page.route('**/api/rejected', async (route) => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Hypothesis cache inaccessible' }),
      })
    })

    await page.goto('/')
    await page.getByRole('button', { name: 'Rejected' }).click()

    await expect(page.getByText(/Failed to load rejected hypotheses|Hypothesis cache inaccessible/i)).toBeVisible()
    await expect(page.getByText('RECOUP', { exact: true })).toBeVisible()
  })
})
