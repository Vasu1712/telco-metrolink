import { fmtPct } from '../format'
import { SEVERITIES } from '../severity'
import type { AuditData } from '../types'
import { ThemeToggle } from './ThemeToggle'

interface HeaderProps {
  data: AuditData
  onShowDevice: (id: string) => void
}

export function Header({ data, onShowDevice }: HeaderProps) {
  const { summary, topology, scores, findings } = data
  const sites = [...new Set(topology.nodes.map((n) => n.site))].sort()
  const versions = [...new Set(topology.nodes.map((n) => n.os_version))]
  const top = summary.highest_risk_device
  const topScore = scores.find((s) => s.device === top)
  const bySeverity = SEVERITIES.filter((s) => summary.findings_by_severity[s] > 0)
    .map((s) => `${summary.findings_by_severity[s]} ${s}`)
    .join(' · ')

  return (
    <header className="topbar">
      <div className="brand">
        <h1>
          MetroLink <span>network compliance audit</span>
        </h1>
        <p>
          IOS-XR {versions.join(', ')} · {topology.nodes.length} routers · {topology.edges.length} links ·{' '}
          {sites.join(', ')}
        </p>
      </div>
      <dl className="stats">
        <div className="stat">
          <dt>Compliance</dt>
          <dd>
            {fmtPct(summary.overall_compliance_pct)}
            <small>
              {summary.passed_checks} of {summary.total_checks} checks
            </small>
          </dd>
        </div>
        <div className="stat">
          <dt>Findings</dt>
          <dd>
            {findings.length}
            <small>{bySeverity}</small>
          </dd>
        </div>
        <div className="stat">
          <dt>Highest risk</dt>
          <dd>
            {top ? (
              <button type="button" className="stat-link" onClick={() => onShowDevice(top)}>
                {top}
              </button>
            ) : (
              'None'
            )}
            {topScore && <small>{topScore.site}</small>}
          </dd>
        </div>
        <div className="stat">
          <dt>Advisories</dt>
          <dd>
            {summary.advisory_count}
            <small>beyond the rules</small>
          </dd>
        </div>
      </dl>
      <ThemeToggle />
    </header>
  )
}
