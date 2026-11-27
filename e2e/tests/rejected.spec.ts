import { test, expect } from '../support/fixtures'

test.describe('Rejected hypotheses tab', () => {
  test('displays rejected hypotheses with specific reasons matching API or displays agent status empty state', async ({
    page,
    apiClient,
  }) => {
    // Fetch /api/rejected directly to cross-check
    const rejRes = await apiClient.get('/api/rejected')
    expect(rejRes.ok()).toBeTruthy()
    const rejData = await rejRes.json()

    await page.goto('/')

    // Navigate to Rejected tab
    await page.getByRole('button', { name: 'Rejected' }).click()

    await expect(page.getByRole('heading', { name: 'Rejected hypotheses' })).toBeVisible()
    await expect(page.getByText('Ideas the agent proposed that SQL evidence did not support.')).toBeVisible()

    if (rejData.rejected && rejData.rejected.length > 0) {
      for (const item of rejData.rejected) {
        await expect(page.getByText(item.title)).toBeVisible()
        await expect(page.getByText(item.reason)).toBeVisible()
      }
    } else {
      // Empty state explains agent status
      await expect(page.getByText(new RegExp(`Discovery agent status: ${rejData.agent_status || 'unavailable'}`))).toBeVisible()
    }
  })
})
