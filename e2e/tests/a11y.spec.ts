import { test, expect } from '../support/fixtures'
import AxeBuilder from '@axe-core/playwright'

test.describe('Accessibility and keyboard navigation', () => {
  test('keyboard-only flow: Tab navigation, Enter to switch tabs, Enter/Space to expand leak row', async ({
    page,
  }) => {
    await page.goto('/')

    // Press Tab to navigate to the tabs
    await page.keyboard.press('Tab')
    await page.keyboard.press('Tab') // moves into navigation buttons

    // Navigate to Evaluation tab via keyboard
    const evalTab = page.getByRole('button', { name: 'Evaluation' })
    await evalTab.focus()
    await page.keyboard.press('Enter')
    await expect(page.getByRole('heading', { name: 'Evaluation' })).toBeVisible()

    // Navigate back to Findings tab
    const findingsTab = page.getByRole('button', { name: 'Findings' })
    await findingsTab.focus()
    await page.keyboard.press('Enter')
    await expect(page.getByTestId('hero-revenue')).toBeVisible()

    // Focus on first leak row button and press Enter or Space to toggle
    const firstLeakRow = page.locator('.leak-row-button').first()
    await firstLeakRow.focus()
    await expect(firstLeakRow).toBeFocused()

    // Press Enter to collapse
    await page.keyboard.press('Enter')
    await expect(firstLeakRow).toHaveAttribute('aria-expanded', 'false')

    // Press Space to expand
    await page.keyboard.press('Space')
    await expect(firstLeakRow).toHaveAttribute('aria-expanded', 'true')
  })

  test('axe a11y audit has zero serious or critical violations across all three tabs in light and dark themes', async ({
    page,
  }) => {
    await page.goto('/')

    const tabs = ['Findings', 'Evaluation', 'Rejected'] as const
    const themes = ['light', 'dark'] as const

    for (const theme of themes) {
      await page.evaluate((t) => document.documentElement.setAttribute('data-theme', t), theme)

      for (const tab of tabs) {
        await page.getByRole('button', { name: tab }).click()

        const accessibilityScanResults = await new AxeBuilder({ page })
          .withTags(['wcag2a', 'wcag2aa'])
          .analyze()

        // Filter for serious and critical violations
        const seriousOrCritical = accessibilityScanResults.violations.filter(
          (v) => v.impact === 'serious' || v.impact === 'critical'
        )

        expect(
          seriousOrCritical,
          `Accessibility violations found on ${tab} tab in ${theme} mode: ${JSON.stringify(seriousOrCritical, null, 2)}`
        ).toEqual([])
      }
    }
  })
})
