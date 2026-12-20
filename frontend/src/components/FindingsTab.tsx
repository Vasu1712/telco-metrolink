import { useEffect } from 'react'
import { SEVERITIES, LEVEL_LABEL, severityRank } from '../severity'
import type { Finding, Focus, Severity } from '../types'
import { EvidenceList } from './Evidence'
import { StatusGlyph, StatusTag } from './Status'

export type ScopeFilter = '' | 'device' | 'network'

interface FindingsTabProps {
  /** Findings already narrowed to the selected router, if any. */
  findings: Finding[]
  deviceFilter: string | null
  severity: Severity | ''
  scope: ScopeFilter
  expanded: string | null
  onSeverity: (severity: Severity | '') => void
  onScope: (scope: ScopeFilter) => void
  onToggle: (findingId: string) => void
  onHover: (focus: Focus | null) => void
}

export function findingFocus(finding: Finding): Focus {
  return { devices: finding.affected_devices, links: finding.link_id ? [finding.link_id] : [] }
}

export function FindingsTab({
  findings,
  deviceFilter,
  severity,
  scope,
  expanded,
  onSeverity,
  onScope,
  onToggle,
  onHover,
}: FindingsTabProps) {
  const inScope = findings.filter((f) => !scope || f.scope === scope)
  const visible = inScope
    .filter((f) => !severity || f.severity === severity)
    .sort((a, b) => severityRank(a.severity) - severityRank(b.severity) || a.finding_id.localeCompare(b.finding_id))
  const count = (s: Severity) => inScope.filter((f) => f.severity === s).length

  // Bring a finding opened from elsewhere (an assistant citation) into view.
  useEffect(() => {
    if (expanded) document.getElementById(`finding-${expanded}`)?.scrollIntoView({ block: 'nearest' })
  }, [expanded])

  return (
    <>
      <div className="filters" role="group" aria-label="Filter findings">
        {/* Toggle chips: pressing the active severity again shows every severity. */}
        {SEVERITIES.filter((s) => count(s) > 0 || severity === s).map((s) => (
          <button
            key={s}
            type="button"
            className="chip"
            aria-pressed={severity === s}
            title={severity === s ? 'Show all severities' : `Show only ${s} findings`}
            onClick={() => onSeverity(severity === s ? '' : s)}
          >
            <StatusGlyph level={s} />
            {LEVEL_LABEL[s]} <span className="chip-count">{count(s)}</span>
          </button>
        ))}
        <select
          className="filter-select"
          value={scope}
          onChange={(e) => onScope(e.target.value as ScopeFilter)}
          aria-label="Rule scope"
        >
          <option value="">Any scope</option>
          <option value="device">Device rules</option>
          <option value="network">Network rules</option>
        </select>
      </div>

      {findings.length === 0 ? (
        <p className="empty">{deviceFilter} passes every applicable rule.</p>
      ) : visible.length === 0 ? (
        <p className="empty">
          No findings match these filters.{' '}
          <button
            type="button"
            className="text-button"
            onClick={() => {
              onSeverity('')
              onScope('')
            }}
          >
            Clear filters
          </button>
        </p>
      ) : (
        <ul className="list">
          {visible.map((finding) => (
            <FindingItem
              key={finding.finding_id}
              finding={finding}
              open={expanded === finding.finding_id}
              onToggle={onToggle}
              onHover={onHover}
            />
          ))}
        </ul>
      )}
    </>
  )
}

function FindingItem({
  finding,
  open,
  onToggle,
  onHover,
}: {
  finding: Finding
  open: boolean
  onToggle: (id: string) => void
  onHover: (focus: Focus | null) => void
}) {
  const bodyId = `finding-body-${finding.finding_id}`
  return (
    <li
      id={`finding-${finding.finding_id}`}
      className={open ? 'item open' : 'item'}
      onPointerEnter={() => onHover(findingFocus(finding))}
      onPointerLeave={() => onHover(null)}
    >
      <button
        type="button"
        className="item-head"
        aria-expanded={open}
        aria-controls={bodyId}
        onClick={() => onToggle(finding.finding_id)}
        onFocus={() => onHover(findingFocus(finding))}
        onBlur={() => onHover(null)}
      >
        <span className="item-meta">
          <StatusTag level={finding.severity} />
          <span className="mono">
            {finding.finding_id} · {finding.rule_id}
          </span>
          <span className="item-target">
            {finding.affected_devices.join(', ')}
            {finding.link_id ? ` · ${finding.link_id}` : ''}
          </span>
        </span>
        <span className="item-title">{finding.rule_name}</span>
        <span className="item-summary">{finding.summary}</span>
      </button>
      {open && (
        <div className="item-body" id={bodyId}>
          <h3>Why it matters</h3>
          <p>{finding.why}</p>
          <h3>Suggested fix, for human review</h3>
          <p>{finding.remediation_hint}</p>
          <h3>Evidence</h3>
          <EvidenceList evidence={finding.evidence} />
        </div>
      )}
    </li>
  )
}
