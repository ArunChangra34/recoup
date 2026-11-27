import { useState, useEffect } from 'react'
import { fetchRejected } from '../api'
import type { RejectedData } from '../api'

export function Rejected() {
  const [data, setData] = useState<RejectedData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    async function load() {
      try {
        const res = await fetchRejected()
        setData(res)
      } catch (e: any) {
        setError(e.message || 'Failed to load rejected hypotheses')
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [])

  if (loading) return <div className="muted-text">Loading rejected hypotheses...</div>
  if (error) return <div className="muted-text">Error: {error}</div>

  const rejectedList = data?.rejected || []
  const agentStatus = data?.agent_status || 'unavailable'

  return (
    <>
      <div className="section-header">
        <h2 className="section-title">Rejected hypotheses</h2>
        <p className="section-caption">
          Ideas the agent proposed that SQL evidence did not support.
        </p>
      </div>

      <div className="rejected-list">
        {rejectedList.map((item, idx) => (
          <div key={idx} className="rejected-item">
            <span className="rejected-title">{item.title}</span>
            <span className="rejected-reason">{item.reason}</span>
          </div>
        ))}

        {rejectedList.length === 0 && (
          <div className="muted-text">
            No rejected hypotheses recorded. (Discovery agent status: {agentStatus})
          </div>
        )}
      </div>
    </>
  )
}
