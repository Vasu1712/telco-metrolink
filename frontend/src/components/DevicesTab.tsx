import { fmtPct, fmtScore } from '../format'
import { bandLevel, roleName, SEVERITIES, type Level } from '../severity'
import type { DeviceScore, Focus, Summary, TopoEdge } from '../types'
import { StatusGlyph, StatusTag } from './Status'

interface DevicesTabProps {
  scores: DeviceScore[]
  edges: TopoEdge[]
  linkSeverity: Map<string, Level>
  summary: Summary
  selectedDevice: string | null
  cutLink: string | null
  onSelectDevice: (id: string) => void
  onCutLink: (id: string) => void
  onHover: (focus: Focus | null) => void
}

// The table view of the map: every value drawn there is readable here without hovering.
export function DevicesTab({
  scores,
  edges,
  linkSeverity,
  summary,
  selectedDevice,
  cutLink,
  onSelectDevice,
  onCutLink,
  onHover,
}: DevicesTabProps) {
  const ranked = [...scores].sort((a, b) => b.weighted_risk_score - a.weighted_risk_score)
  const weights = summary.scoring_formula.severity_weights

  return (
    <>
      <section className="table-section" aria-labelledby="routers-heading">
        <h2 id="routers-heading" className="section-title">
          Routers by weighted risk
        </h2>
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Router</th>
              <th scope="col">Risk</th>
              <th scope="col" className="num">
                Weight
              </th>
              <th scope="col" className="num">
                Findings
              </th>
              <th scope="col" className="num">
                Compliance
              </th>
            </tr>
          </thead>
          <tbody>
            {ranked.map((score) => (
              <tr
                key={score.device}
                className={selectedDevice === score.device ? 'selected' : undefined}
                onPointerEnter={() => onHover({ devices: [score.device], links: [] })}
                onPointerLeave={() => onHover(null)}
              >
                <th scope="row">
                  <button
                    type="button"
                    className="row-button"
                    aria-pressed={selectedDevice === score.device}
                    onClick={() => onSelectDevice(score.device)}
                  >
                    {score.device}
                  </button>
                  <span className="cell-sub" title={roleName(score.role)}>
                    {score.role} · {score.site}
                  </span>
                </th>
                <td>
                  <span className="risk-cell">
                    <StatusTag level={bandLevel(score.risk_band)} />
                    <span className="muted">{fmtScore(score.weighted_risk_score)}</span>
                  </span>
                </td>
                <td className="num" title={score.criticality_rationale}>
                  {score.criticality_multiplier}×
                </td>
                <td className="num">{score.finding_count}</td>
                <td className="num">{fmtPct(score.compliance_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="footnote">
          Weighted risk is the sum of finding weights (
          {SEVERITIES.map((s) => `${s} ${weights[s]}`).join(', ')}) times the router&apos;s criticality weight. Hover a
          weight for its reason.
        </p>
      </section>

      <section className="table-section" aria-labelledby="links-heading">
        <h2 id="links-heading" className="section-title">
          Links
        </h2>
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Link</th>
              <th scope="col">Between</th>
              <th scope="col" className="num">
                Metric
              </th>
              <th scope="col" className="num">
                MTU
              </th>
              <th scope="col">
                <span className="visually-hidden">What-if</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {edges.map((edge) => {
              const severity = linkSeverity.get(edge.id)
              const mismatch = edge.mtu_a !== edge.mtu_b
              const cut = cutLink === edge.id
              return (
                <tr
                  key={edge.id}
                  className={cut ? 'selected' : undefined}
                  onPointerEnter={() => onHover({ devices: [edge.source, edge.target], links: [edge.id] })}
                  onPointerLeave={() => onHover(null)}
                >
                  <th scope="row">
                    <span className="link-id">
                      {severity && <StatusGlyph level={severity} />}
                      {edge.id}
                    </span>
                  </th>
                  <td>
                    {edge.source} ↔ {edge.target}
                  </td>
                  <td className="num">{edge.igp_metric}</td>
                  <td className="num">
                    {mismatch ? (
                      <span title="MTU differs between the two ends">
                        {edge.mtu_a ?? '?'} / {edge.mtu_b ?? '?'}
                      </span>
                    ) : (
                      (edge.mtu_a ?? '?')
                    )}
                  </td>
                  <td className="num">
                    <button
                      type="button"
                      className="text-button"
                      aria-pressed={cut}
                      aria-label={cut ? `Restore link ${edge.id}` : `Simulate cutting link ${edge.id}`}
                      onClick={() => onCutLink(edge.id)}
                    >
                      {cut ? 'Restore' : 'Cut'}
                    </button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </section>
    </>
  )
}
