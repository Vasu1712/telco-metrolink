import { useEffect } from 'react'
import { severityRank } from '../severity'
import type { Advisory, Focus } from '../types'
import { EvidenceList } from './Evidence'
import { StatusTag } from './Status'

interface AdvisoriesTabProps {
  advisories: Advisory[]
  deviceFilter: string | null
  expanded: string | null
  onToggle: (advisoryId: string) => void
  onHover: (focus: Focus | null) => void
}

export function advisoryFocus(advisory: Advisory): Focus {
  return { devices: advisory.affected_devices, links: [] }
}

export function AdvisoriesTab({ advisories, deviceFilter, expanded, onToggle, onHover }: AdvisoriesTabProps) {
  const sorted = [...advisories].sort((a, b) => severityRank(a.severity) - severityRank(b.severity))

  useEffect(() => {
    if (expanded) document.getElementById(`advisory-${expanded}`)?.scrollIntoView({ block: 'nearest' })
  }, [expanded])

  return (
    <>
      <p className="tab-intro">Architectural risks found beyond the 10 compliance rules.</p>
      {sorted.length === 0 ? (
        <p className="empty">No advisories involve {deviceFilter}.</p>
      ) : (
        <ul className="list">
          {sorted.map((advisory) => {
            const open = expanded === advisory.advisory_id
            const bodyId = `advisory-body-${advisory.advisory_id}`
            const allRouters = advisory.affected_devices.length > 4
            return (
              <li
                key={advisory.advisory_id}
                id={`advisory-${advisory.advisory_id}`}
                className={open ? 'item open' : 'item'}
                onPointerEnter={() => onHover(advisoryFocus(advisory))}
                onPointerLeave={() => onHover(null)}
              >
                <button
                  type="button"
                  className="item-head"
                  aria-expanded={open}
                  aria-controls={bodyId}
                  onClick={() => onToggle(advisory.advisory_id)}
                  onFocus={() => onHover(advisoryFocus(advisory))}
                  onBlur={() => onHover(null)}
                >
                  <span className="item-meta">
                    <StatusTag level={advisory.severity} />
                    <span className="mono">{advisory.advisory_id}</span>
                    <span className="item-target">
                      {allRouters ? `${advisory.affected_devices.length} routers` : advisory.affected_devices.join(', ')}
                    </span>
                  </span>
                  <span className="item-title">{advisory.title}</span>
                  <span className="item-summary">{advisory.summary}</span>
                </button>
                {open && (
                  <div className="item-body" id={bodyId}>
                    <h3>Recommendation</h3>
                    <p>{advisory.recommendation}</p>
                    {allRouters && (
                      <>
                        <h3>Routers</h3>
                        <p>{advisory.affected_devices.join(', ')}</p>
                      </>
                    )}
                    {advisory.evidence.length > 0 && (
                      <>
                        <h3>Evidence</h3>
                        <EvidenceList evidence={advisory.evidence} />
                      </>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </>
  )
}
