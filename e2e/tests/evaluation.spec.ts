import { test, expect } from '../support/fixtures'

test.describe('Evaluation tab', () => {
  test('metric cells match API mean, per-type table rows match results.json, and noisy-run block is present', async ({
    page,
    apiData,
  }) => {
    await page.goto('/')

    // Switch to Evaluation tab
    await page.getByRole('button', { name: 'Evaluation' }).click()

    // Verify caption
    await expect(page.getByText('Findings matched to planted leaks by ID')).toBeVisible()

    // Verify 4 metric cells
    const evalData = apiData.evalData as any
    const summary = evalData.summary || {}
    const precision = summary.precision?.mean ?? evalData.precision
    const recall = summary.recall?.mean ?? evalData.recall
    const rupeeRecall = summary.rupee_recall?.mean ?? evalData.rupee_recall
    const cleanFp = summary.clean_fp_per_100k?.mean ?? evalData.false_positives_per_100k_rows

    const fmtPct = (val: number) => `${(val * 100).toFixed(2)}%`
    const fmtNum = (val: number) => val.toFixed(2)

    await expect(page.getByTestId('metric-precision').getByText(fmtPct(precision))).toBeVisible()
    await expect(page.getByTestId('metric-recall').getByText(fmtPct(recall))).toBeVisible()
    await expect(page.getByTestId('metric-rupee-recall').getByText(fmtPct(rupeeRecall))).toBeVisible()
    await expect(page.getByTestId('metric-clean-fp').getByText(fmtNum(cleanFp))).toBeVisible()

    // Verify per-leak-type table has one row per leak type
    const byLeakType = evalData.by_leak_type || evalData.per_leak_type || {}
    const leakTypes = Object.keys(byLeakType)
    for (const lt of leakTypes) {
      await expect(page.getByRole('cell', { name: lt })).toBeVisible()
    }

    // Verify noisy-run block is present
    await expect(page.getByText('Real Noise Degradation Run (30% Perturbation)')).toBeVisible()
  })
})
