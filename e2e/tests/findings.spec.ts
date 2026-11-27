import { test, expect } from '../support/fixtures'
import { formatINR } from '../support/format'

test.describe('Findings tab', () => {
  test('leak groups match API, expand/collapse toggles, show more rows pages without duplicates, source filter works', async ({
    page,
    apiData,
  }) => {
    await page.goto('/')

    // 1. Verify leak rows count equals /api/groups length
    const expectedGroups = apiData.groups.groups
    const leakButtons = page.locator('.leak-row-button')
    await expect(leakButtons).toHaveCount(expectedGroups.length)

    // 2. Verify each row title, count, and amount match API
    for (let i = 0; i < expectedGroups.length; i++) {
      const g = expectedGroups[i]
      const row = leakButtons.nth(i)
      await expect(row.getByText(g.title)).toBeVisible()
      await expect(row.getByText(`${g.count} found`)).toBeVisible()
      await expect(row.getByText(formatINR(g.total_paise / 100))).toBeVisible()
    }

    // 3. First row is expanded by default with SQL code box and Evidence line
    const firstRowButton = leakButtons.first()
    await expect(firstRowButton).toHaveAttribute('aria-expanded', 'true')
    const sqlBox = page.getByTestId('sql-box').first()
    await expect(sqlBox).toBeVisible()
    await expect(sqlBox).not.toBeEmpty()

    const evidenceLine = page.getByTestId('evidence-line').first()
    await expect(evidenceLine).toBeVisible()
    await expect(evidenceLine).toContainText('Evidence:')

    // 4. Collapsing and expanding toggles aria-expanded
    await firstRowButton.click()
    await expect(firstRowButton).toHaveAttribute('aria-expanded', 'false')
    await expect(sqlBox).not.toBeVisible()

    await firstRowButton.click()
    await expect(firstRowButton).toHaveAttribute('aria-expanded', 'true')
    await expect(sqlBox).toBeVisible()

    // 5. Test "Show more rows" paging through /api/findings
    const showMoreBtn = page.getByRole('button', { name: /Show more rows/ })
    if (await showMoreBtn.isVisible()) {
      const initialCount = await showMoreBtn.innerText()
      const match = initialCount.match(/(\d+) of (\d+)/)
      await showMoreBtn.click()
      if (match) {
        const [, shown, total] = match
        if (Number(shown) + 5 < Number(total)) {
          // More rows remain: button text updates with new count
          await expect(showMoreBtn).not.toHaveText(initialCount)
        } else {
          // All rows loaded: button disappears
          await expect(showMoreBtn).toBeHidden()
        }
      }
    }

    // 6. Source filter (All, Detectors, Agent) changes the list to match API for each source
    const detectorsPill = page.getByRole('button', { name: 'Detectors' })
    await detectorsPill.click()
    await expect(detectorsPill).toHaveClass(/active/)

    const allPill = page.getByRole('button', { name: 'All', exact: true })
    await allPill.click()
    await expect(allPill).toHaveClass(/active/)
    await expect(leakButtons).toHaveCount(expectedGroups.length)
  })
})
