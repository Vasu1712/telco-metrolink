import { plural } from '../format'
import type { PathChange, TopoEdge, WhatIfResult } from '../types'
import { StatusTag } from './Status'

interface WhatIfCardProps {
  edges: TopoEdge[]
  cutLink: string | null
  result: WhatIfResult | null
  loading: boolean
  error: string | null
  onCut: (linkId: string | null) => void
  /** Called with the routers along a path while its row is hovered or focused. */
  onHoverPath: (path: string[] | null) => void
}

export function WhatIfCard({ edges, cutLink, result, loading, error, onCut, onHoverPath }: WhatIfCardProps) {
  return (
    <section className="whatif" aria-labelledby="whatif-title">
      <div className="whatif-head">
        <h2 id="whatif-title">What-if link cut</h2>
        <select
          value={cutLink ?? ''}
          onChange={(e) => onCut(e.target.value || null)}
          aria-label="Link to cut"
        >
          <option value="">Choose a link…</option>
          {edges.map((edge) => (
            <option key={edge.id} value={edge.id}>
              {edge.id} · {edge.source}–{edge.target}
            </option>
          ))}
        </select>
        {cutLink && (
          <button type="button" className="text-button" onClick={() => onCut(null)}>
            Restore
          </button>
        )}
      </div>
      <div aria-live="polite">
        {!cutLink && (
          <p className="whatif-idle">Cut a link to see which shortest paths reroute and whether any router is cut off.</p>
        )}
        {cutLink && loading && <p className="whatif-idle">Recomputing shortest paths…</p>}
        {cutLink && error && (
          <p className="whatif-idle">
            <StatusTag level="critical" label="Simulation failed" /> {error}
          </p>
        )}
        {result && <Outcome result={result} onHoverPath={onHoverPath} />}
      </div>
    </section>
  )
}

function Outcome({ result, onHoverPath }: { result: WhatIfResult; onHoverPath: (path: string[] | null) => void }) {
  const { isolated_devices: isolated, disconnected_pair_count: disconnected, affected_pair_count: affected } = result
  let headline
  if (isolated.length > 0) {
    headline = (
      <>
        <StatusTag level="critical" label={`${isolated.join(', ')} isolated`} />
        <span>{plural(disconnected, 'router pair')} lose connectivity</span>
      </>
    )
  } else if (disconnected > 0) {
    headline = <StatusTag level="high" label={`${plural(disconnected, 'router pair')} disconnected`} />
  } else if (affected > 0) {
    headline = (
      <>
        <StatusTag level="ok" label="No router isolated" />
        <span>{plural(affected, 'path')} reroute</span>
      </>
    )
  } else {
    headline = <StatusTag level="ok" label="No shortest path changes" />
  }

  return (
    <>
      <p className="whatif-headline">{headline}</p>
      {result.changes.length > 0 && (
        <ul className="path-list">
          {result.changes.map((change) => (
            <PathRow key={`${change.source}-${change.target}`} change={change} onHoverPath={onHoverPath} />
          ))}
        </ul>
      )}
    </>
  )
}

function PathRow({ change, onHoverPath }: { change: PathChange; onHoverPath: (path: string[] | null) => void }) {
  const path = change.after_path ?? change.before_path
  const show = () => onHoverPath(path)
  const hide = () => onHoverPath(null)
  return (
    <li tabIndex={0} onPointerEnter={show} onPointerLeave={hide} onFocus={show} onBlur={hide}>
      <span className="path-pair">
        {change.source} ↔ {change.target}
      </span>
      {change.after_path ? (
        <>
          <span className="path-route">{change.after_path.join(' → ')}</span>
          <span className="path-cost">
            cost {change.before_cost} → {change.after_cost}
            {change.cost_delta ? ` (+${change.cost_delta})` : ''}
          </span>
        </>
      ) : (
        <>
          <span className="path-route">was {change.before_path.join(' → ')}</span>
          <span className="path-cost">no path</span>
        </>
      )}
    </li>
  )
}
