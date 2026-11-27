import { useState, useEffect } from 'react'
import { fetchEval } from '../api'

export function Evaluation() {
  const [evalData, setEvalData] = useState<Record<string, any> | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    async function load() {
      try {
        const data = await fetchEval()
        setEvalData(data)
      } catch (e: any) {
        setError(e.message || 'Evaluation results not available. Run `make eval` first.')
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [])

  if (loading) return <div className="muted-text">Loading benchmark evaluation results...</div>
  if (error || !evalData) return <div className="muted-text">{error || 'No evaluation data found.'}</div>

  const summary = evalData.summary || {}
  const precision = summary.precision?.mean ?? evalData.precision ?? null
  const recall = summary.recall?.mean ?? evalData.recall ?? null
  const rupeeRecall = summary.rupee_recall?.mean ?? evalData.rupee_recall ?? null
  const cleanFp = summary.clean_fp_per_100k?.mean ?? evalData.false_positives_per_100k_rows ?? null

  const byLeakType = evalData.by_leak_type || {}
  const noisyRun = evalData.noisy_run || {}

  const fmtPct = (val: number | null) => (val !== null && val !== undefined ? `${(val * 100).toFixed(2)}%` : '—')
  const fmtNum = (val: number | null) => (val !== null && val !== undefined ? val.toFixed(2) : '—')

  return (
    <>
      <div className="section-header">
        <h2 className="section-title">Evaluation</h2>
        <p className="section-caption">
          Findings matched to planted leaks by ID. Noise run uses real noise injection.
        </p>
      </div>

      <div className="metrics-grid">
        <div className="metric-cell" data-testid="metric-precision">
          <span className="metric-label">Precision</span>
          <span className="metric-val">{fmtPct(precision)}</span>
        </div>
        <div className="metric-cell" data-testid="metric-recall">
          <span className="metric-label">Recall</span>
          <span className="metric-val">{fmtPct(recall)}</span>
        </div>
        <div className="metric-cell" data-testid="metric-rupee-recall">
          <span className="metric-label">Rupee recall</span>
          <span className="metric-val">{fmtPct(rupeeRecall)}</span>
        </div>
        <div className="metric-cell" data-testid="metric-clean-fp">
          <span className="metric-label">False positives per 100k rows</span>
          <span className="metric-val">{fmtNum(cleanFp)}</span>
        </div>
      </div>

      <div className="eval-table-container" tabIndex={0} role="region" aria-label="Per-leak-type breakdown table">
        <h3 className="eval-table-title">Per-Leak-Type Breakdown (Seed 42)</h3>
        <table className="plain-table">
          <thead>
            <tr>
              <th>Leak Type</th>
              <th className="num">Planted</th>
              <th className="num">Found</th>
              <th className="num">TP</th>
              <th className="num">FP</th>
              <th className="num">Precision</th>
              <th className="num">Recall</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(byLeakType).map(([lt, stats]: [string, any]) => (
              <tr key={lt}>
                <td>{lt}</td>
                <td className="num">{stats.planted_count ?? '—'}</td>
                <td className="num">{stats.detected_count ?? '—'}</td>
                <td className="num">{stats.tp ?? '—'}</td>
                <td className="num">{stats.fp ?? '—'}</td>
                <td className="num">{stats.precision !== undefined ? `${(stats.precision * 100).toFixed(1)}%` : '—'}</td>
                <td className="num">{stats.recall !== undefined ? `${(stats.recall * 100).toFixed(1)}%` : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="noisy-block">
        <h3 className="eval-table-title">Real Noise Degradation Run (30% Perturbation)</h3>
        <p className="section-caption">
          Precision: <strong>{fmtPct(noisyRun.precision ?? null)}</strong> · Recall: <strong>{fmtPct(noisyRun.recall ?? null)}</strong> · Rupee Recall: <strong>{fmtPct(noisyRun.rupee_recall ?? null)}</strong>
        </p>
      </div>
    </>
  )
}
