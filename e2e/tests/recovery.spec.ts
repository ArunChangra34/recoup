import { test, expect } from '../support/fixtures'

test.describe('Recovery action execution', () => {
  test('creates recovery action without client-sent amount, displays simulated label, and handles 500 cleanly', async ({
    page,
  }) => {
    await page.goto('/')

    // Intercept POST /api/recovery/* to verify client sends NO amount field in request body
    let interceptedRequestBody: any = null
    await page.route('**/api/recovery/*', async (route) => {
      if (route.request().method() === 'POST') {
        const postData = route.request().postData()
        interceptedRequestBody = postData ? JSON.parse(postData) : {}
      }
      await route.continue()
    })

    const recoveryBtn = page.getByRole('button', { name: 'Create recovery action' }).first()
    await expect(recoveryBtn).toBeVisible()
    await recoveryBtn.click()

    // Assert request body contains NO amount or amount_paise field
    expect(interceptedRequestBody).not.toBeNull()
    expect(interceptedRequestBody).not.toHaveProperty('amount')
    expect(interceptedRequestBody).not.toHaveProperty('amount_paise')

    // In mocked/simulated environment (no live Razorpay keys), UI displays "Simulated" note
    await expect(page.getByText('Simulated (no Razorpay keys configured)')).toBeVisible()

    // Now test a mocked 500 response from /api/recovery/*
    await page.route('**/api/recovery/*', async (route) => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Simulated payment gateway timeout' }),
      })
    })

    // Click again to trigger the 500 response
    await recoveryBtn.click()

    // Assert inline error message is shown and application does not crash
    await expect(page.getByText(/Simulated payment gateway timeout|Failed to create recovery action/i)).toBeVisible()
    // Verify header and page remain intact
    await expect(page.getByText('RECOUP', { exact: true })).toBeVisible()
  })
})
