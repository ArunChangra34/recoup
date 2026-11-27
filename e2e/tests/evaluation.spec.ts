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
    const evalData = apiData.evalData
    const mean = evalData.mean_metrics

    const fmtPct = (val: number) => `${(val * 100).toFixed(2)}%`
    const fmtNum = (val: number) => val.toFixed(2)

    await expect(page.getByTestId('metric-precision').getByText(fmtPct(mean.precision))).toBeVisible()
    await expect(page.getByTestId('metric-recall').getByText(fmtPct(mean.recall))).toBeVisible()
    await expect(page.getByTestId('metric-rupee-recall').getByText(fmtPct(mean.rupee_recall))).toBeVisible()
    await expect(page.getByTestId('metric-clean-fp').getByText(fmtNum(mean.clean_fp_per_100k_rows))).toBeVisible()

    // Verify per-leak-type table has one row per leak type
    const leakTypes = Object.keys(evalData.per_leak_type)
    for (const lt of leakTypes) {
      await expect(page.getByRole('cell', { name: lt })).toBeVisible()
    }

    // Verify noisy-run block is present
    await expect(page.getByText('Degradation Benchmark (30% Injected Noise)')).toBeVisible()
  })
})
