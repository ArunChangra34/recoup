import { useState, useEffect, useRef } from 'react'
import type {
  SummaryData,
  LeakGroupItem
} from '../api'
import {
  fetchSummary,
  fetchGroups,
  formatINR
} from '../api'
import { LeakRow } from './LeakRow'

export function Findings() {
  const [summary, setSummary] = useState<SummaryData | null>(null)
  const [groups, setGroups] = useState<LeakGroupItem[]>([])
  const [sourceFilter, setSourceFilter] = useState<'All' | 'Detectors' | 'Agent'>('All')
  const [openLeakType, setOpenLeakType] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const isFirstMount = useRef(true)

  useEffect(() => {
    let ignore = false
    async function init() {
      try {
        const [sumData, grpData] = await Promise.all([
          fetchSummary(),
          fetchGroups('All')
        ])
        if (!ignore) {
          setSummary(sumData)
          setGroups(grpData.groups)
          if (grpData.groups.length > 0) {
            setOpenLeakType(grpData.groups[0].leak_type)
          }
        }
      } catch (e: any) {
        if (!ignore) {
          setError(e.message || 'Error loading findings data')
        }
      } finally {
        if (!ignore) {
          setLoading(false)
        }
      }
    }
    init()
    return () => {
      ignore = true
    }
  }, [])

  useEffect(() => {
    if (isFirstMount.current) {
      isFirstMount.current = false
      return
    }
    let ignore = false
    async function filterChange() {
      try {
        const grpData = await fetchGroups(sourceFilter)
        if (!ignore) {
          setGroups(grpData.groups)
        }
      } catch (e: any) {
        if (!ignore) {
          setError(e.message || 'Error updating groups')
        }
      }
    }
    filterChange()
    return () => {
      ignore = true
    }
  }, [sourceFilter])

  if (loading && !summary) {
    return <div className="muted-text">Loading findings and summary...</div>
  }

  if (error && !summary) {
    return <div className="muted-text">Error: {error}</div>
  }

  const agentStatusText = summary?.agent_status === 'live'
    ? 'live'
    : (summary?.agent_status === 'replayed' ? 'replayed from recorded run' : 'unavailable')

  return (
    <>
      <div className="findings-hero">
        <span className="hero-label">Recoverable revenue</span>
        <span className="hero-value" data-testid="hero-revenue">
          {summary ? formatINR(summary.total_recoverable_inr) : '₹0.00'}
        </span>
        <span className="hero-caption">
          {summary?.total_findings || 0} findings · every figure is the result of an executed SQL query
        </span>
      </div>

      <div className="filter-row">
        <span className="filter-label">Source</span>
        <div className="filter-pills">
          {(['All', 'Detectors', 'Agent'] as const).map(pill => (
            <button
              key={pill}
              className={`pill-btn ${sourceFilter === pill ? 'active' : ''}`}
              onClick={() => setSourceFilter(pill)}
            >
              {pill}
            </button>
          ))}
        </div>
      </div>

      <div className="agent-status-line">
        Discovery agent: {agentStatusText}
      </div>

      <div className="leak-list">
        {groups.map(group => (
          <LeakRow
            key={group.leak_type}
            group={group}
            isOpen={openLeakType === group.leak_type}
            onToggle={() => setOpenLeakType(openLeakType === group.leak_type ? null : group.leak_type)}
            currentSource={sourceFilter}
          />
        ))}
        {groups.length === 0 && (
          <div className="muted-text">No findings for selected source filter.</div>
        )}
      </div>
    </>
  )
}
