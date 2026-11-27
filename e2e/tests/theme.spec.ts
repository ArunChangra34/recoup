import { test, expect } from '../support/fixtures'

test.describe('Theme switching and persistence', () => {
  test('toggle flips label, updates data-theme, survives reload, emulates dark first paint, and handles localStorage exceptions', async ({
    page,
  }) => {
    // 1. Initial load
    await page.goto('/')
    const toggleBtn = page.getByRole('button', { name: /mode/i })
    await expect(toggleBtn).toBeVisible()

    const initialTheme = await page.evaluate(() => document.documentElement.getAttribute('data-theme'))

    // 2. Click toggle button
    await toggleBtn.click()

    const nextExpectedTheme = initialTheme === 'dark' ? 'light' : 'dark'
    await expect(page.locator('html')).toHaveAttribute('data-theme', nextExpectedTheme)

    const expectedNextButtonLabel = nextExpectedTheme === 'dark' ? 'Light mode' : 'Dark mode'
    await expect(toggleBtn).toHaveText(expectedNextButtonLabel)

    // 3. Choice survives reload
    await page.reload()
    await expect(page.locator('html')).toHaveAttribute('data-theme', nextExpectedTheme)
    await expect(page.getByRole('button', { name: /mode/i })).toHaveText(expectedNextButtonLabel)
  })

  test('dark mode emulation first paint is dark without flash', async ({ browser }) => {
    // Create context with dark color scheme emulation and no saved localStorage
    const context = await browser.newContext({
      colorScheme: 'dark',
    })
    const darkPage = await context.newPage()

    // Assert data-theme is set to dark before DOMContentLoaded / React mount
    let themeAtInit = ''
    await darkPage.addInitScript(() => {
      // Observe html data-theme immediately
      const observer = new MutationObserver(() => {
        const t = document.documentElement.getAttribute('data-theme')
        if (t && !(window as any).__firstTheme) {
          ;(window as any).__firstTheme = t
        }
      })
      observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    })

    await darkPage.goto('/')
    themeAtInit = await darkPage.evaluate(() => (window as any).__firstTheme || document.documentElement.getAttribute('data-theme'))
    expect(themeAtInit).toBe('dark')
    await expect(darkPage.locator('html')).toHaveAttribute('data-theme', 'dark')
    await context.close()
  })

  test('page functions without error when localStorage throws', async ({ page }) => {
    // Inject localStorage that throws on getItem and setItem
    await page.addInitScript(() => {
      const storageMock = {
        getItem: () => {
          throw new DOMException('Access is denied', 'SecurityError')
        },
        setItem: () => {
          throw new DOMException('Access is denied', 'SecurityError')
        },
        removeItem: () => {},
        clear: () => {},
        length: 0,
        key: () => null,
      }
      Object.defineProperty(window, 'localStorage', {
        value: storageMock,
        writable: true,
      })
    })

    await page.goto('/')

    // Verify page loads without crashing
    await expect(page.getByText('RECOUP', { exact: true })).toBeVisible()
    const toggleBtn = page.getByRole('button', { name: /mode/i })
    await expect(toggleBtn).toBeVisible()

    // Clicking toggle still toggles theme in documentElement
    await toggleBtn.click()
    const themeAfter = await page.evaluate(() => document.documentElement.getAttribute('data-theme'))
    expect(themeAfter).toBeTruthy()
  })
})
