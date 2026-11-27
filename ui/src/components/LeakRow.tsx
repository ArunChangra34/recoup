import { useState, useEffect, useCallback } from 'react'
import type {
  LeakGroupItem,
  FindingItem,
  RecoveryActionResponse
} from '../api'
import {
  fetchFindings,
  createRecoveryAction,
  formatINR
} from '../api'

interface LeakRowProps {
  group: LeakGroupItem
  isOpen: boolean
  onToggle: () => void
  currentSource: string
}

export function LeakRow({ group, isOpen, onToggle, currentSource }: LeakRowProps) {
  const [findings, setFindings] = useState<FindingItem[]>([])
  const [totalFindings, setTotalFindings] = useState(group.count)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [recovering, setRecovering] = useState<string | null>(null)
  const [recoveryResults, setRecoveryResults] = useState<Record<string, RecoveryActionResponse>>({})
  const [recoveryErrors, setRecoveryErrors] = useState<Record<string, string>>({})

  const loadRows = useCallback(async (newOffset: number) => {
    setLoading(true)
    setError(null)
    try {
      const data = await fetchFindings(group.leak_type, currentSource, 5, newOffset)
      if (newOffset === 0) {
        setFindings(data.findings)
      } else {
        setFindings(prev => [...prev, ...data.findings])
      }
      setTotalFindings(data.total)
      setOffset(newOffset)
    } catch (e: any) {
      setError(e.message || 'Error loading findings')
    } finally {
      setLoading(false)
    }
  }, [group.leak_type, currentSource])

  useEffect(() => {
    let active = true
    if (isOpen && findings.length === 0 && !loading) {
      fetchFindings(group.leak_type, currentSource, 5, 0)
        .then(data => {
          if (!active) return
          setFindings(data.findings)
          setTotalFindings(data.total)
          setOffset(0)
        })
        .catch(e => {
          if (!active) return
          setError(e.message || 'Error loading findings')
        })
    }
    return () => {
      active = false
    }
  }, [isOpen, findings.length, loading, group.leak_type, currentSource])

  async function handleCreateRecovery(findingId: string) {
    setRecovering(findingId)
    setRecoveryErrors(prev => ({ ...prev, [findingId]: '' }))
    try {
      const res = await createRecoveryAction(findingId)
      setRecoveryResults(prev => ({ ...prev, [findingId]: res }))
    } catch (e: any) {
      setRecoveryErrors(prev => ({ ...prev, [findingId]: e.message || 'Failed to create recovery action' }))
    } finally {
      setRecovering(null)
    }
  }

  const primaryFinding = findings[0]
  const evidenceCount = totalFindings

  return (
    <div className="leak-item">
      <button
        className="leak-row-button"
        onClick={onToggle}
        aria-expanded={isOpen}
      >
        <span className="leak-title">{group.title}</span>
        <span className="leak-count">{group.count} found</span>
        <span className="leak-amount">{formatINR(group.total_paise / 100)}</span>
      </button>

      {isOpen && (
        <div className="leak-details">
          {error && <div className="muted-text">{error}</div>}
          
          {primaryFinding ? (
            <>
              <pre
                className="sql-box"
                data-testid="sql-box"
                tabIndex={0}
                role="region"
                aria-label="Executed SQL query"
              >
                <code>{primaryFinding.sql}</code>
              </pre>

              {primaryFinding.evidence && primaryFinding.evidence.length > 0 && (
                <div className="evidence-line" data-testid="evidence-line">
                  Evidence: {primaryFinding.evidence[0].table} · {primaryFinding.evidence[0].primary_key} · <code>{primaryFinding.evidence[0].primary_key_value}</code>
                  {evidenceCount > 1 && ` and ${evidenceCount - 1} more rows`}
                </div>
              )}

              {findings.length < totalFindings && (
                <button
                  className="show-more-btn"
                  onClick={() => loadRows(offset + 5)}
                  disabled={loading}
                >
                  {loading ? 'Loading...' : `Show more rows (${findings.length} of ${totalFindings})`}
                </button>
              )}

              <div className="action-row">
                <button
                  className="primary-btn"
                  onClick={() => handleCreateRecovery(primaryFinding.finding_id)}
                  disabled={recovering === primaryFinding.finding_id}
                >
                  {recovering === primaryFinding.finding_id ? 'Creating...' : 'Create recovery action'}
                </button>

                {recoveryResults[primaryFinding.finding_id] && (
                  <div className="action-result">
                    {recoveryResults[primaryFinding.finding_id].short_url ? (
                      <div>
                        Payment Link: <a href={recoveryResults[primaryFinding.finding_id].short_url} target="_blank" rel="noopener noreferrer">{recoveryResults[primaryFinding.finding_id].short_url}</a>
                      </div>
                    ) : (
                      <div>{recoveryResults[primaryFinding.finding_id].description}</div>
                    )}
                    <span className="action-result-note">
                      {' · '}{recoveryResults[primaryFinding.finding_id].note}
                    </span>
                  </div>
                )}

                {recoveryErrors[primaryFinding.finding_id] && (
                  <div className="action-result" style={{ color: 'var(--sub)' }}>
                    Error: {recoveryErrors[primaryFinding.finding_id]}
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="muted-text">{loading ? 'Loading evidence and SQL...' : 'No findings available.'}</div>
          )}
        </div>
      )}
    </div>
  )
}
