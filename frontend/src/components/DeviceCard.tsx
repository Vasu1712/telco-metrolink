import { fmtPct, fmtScore } from '../format'
import { bandLevel, roleName } from '../severity'
import type { DeviceDetail, DeviceScore, TopoEdge, TopoNode } from '../types'
import { StatusTag } from './Status'

interface DeviceCardProps {
  node: TopoNode
  score: DeviceScore | undefined
  links: TopoEdge[]
  detail: DeviceDetail | null
  detailError: string | null
  onClose: () => void
}

export function DeviceCard({ node, score, links, detail, detailError, onClose }: DeviceCardProps) {
  const isolated = detail?.blast_radius.isolated_other_devices ?? []
  let failure: string
  if (detail) {
    failure = isolated.length
      ? `Isolates ${isolated.join(', ')}.`
      : 'Every other router stays reachable over alternate paths.'
  } else {
    failure = detailError ? 'Unavailable.' : 'Checking…'
  }

  return (
    <section className="device-card" aria-label={`Selected router ${node.id}`}>
      <div className="device-card-head">
        <h2>{node.id}</h2>
        <StatusTag level={bandLevel(node.risk_band)} />
        <span className="device-card-score">{fmtScore(node.weighted_risk_score)} weighted risk</span>
        <button type="button" className="icon-button" aria-label={`Clear ${node.id} selection`} onClick={onClose}>
          <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
            <path d="M2 2l8 8M10 2l-8 8" />
          </svg>
        </button>
      </div>
      <p className="device-card-sub">
        {roleName(node.role)} · {node.site} · {node.model} · <span className="mono">{node.loopback}</span>
      </p>
      <dl className="facts">
        {score && (
          <>
            <dt>Criticality</dt>
            <dd>
              {score.criticality_multiplier}× <span className="muted">· {score.criticality_rationale}</span>
            </dd>
            <dt>Compliance</dt>
            <dd>
              {fmtPct(score.compliance_pct)}{' '}
              <span className="muted">
                · {score.passed_checks} of {score.total_checks} checks pass
              </span>
            </dd>
          </>
        )}
        <dt>Links</dt>
        <dd>
          {links
            .map((link) => `${link.id} to ${link.source === node.id ? link.target : link.source}`)
            .join(' · ')}
        </dd>
        <dt>If it fails</dt>
        <dd>{failure}</dd>
      </dl>
    </section>
  )
}
