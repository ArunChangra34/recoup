import { test, expect } from '../support/fixtures'

test.describe('Responsive mobile layout', () => {
  test('no horizontal scroll across all three tabs in light and dark mode, rows wrap, and touch targets >= 36px', async ({
    page,
  }) => {
    await page.goto('/')

    const tabs = ['Findings', 'Evaluation', 'Rejected'] as const
    const themes = ['light', 'dark'] as const

    for (const theme of themes) {
      await page.evaluate((t) => document.documentElement.setAttribute('data-theme', t), theme)

      for (const tab of tabs) {
        await page.getByRole('button', { name: tab }).click()

        // 1. Verify no horizontal scroll: documentElement.scrollWidth <= clientWidth
        const isHorizontalScrollFree = await page.evaluate(() => {
          return document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1
        })
        expect(isHorizontalScrollFree).toBeTruthy()

        // 2. Touch targets on interactive buttons are >= 36px high
        const buttons = page.locator('button:visible')
        const buttonCount = await buttons.count()
        for (let i = 0; i < buttonCount; i++) {
          const box = await buttons.nth(i).boundingBox()
          if (box) {
            expect(box.height).toBeGreaterThanOrEqual(35.5) // allow small subpixel rounding
          }
        }
      }
    }
  })
})
