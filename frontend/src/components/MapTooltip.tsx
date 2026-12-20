import type { NetworkLayout, Point } from '../geo'
import { fmtPct, fmtScore, plural } from '../format'
import { bandLevel, roleName } from '../severity'
import type { Finding, TopoEdge, TopoNode } from '../types'
import { StatusTag } from './Status'
import type { HoverTarget } from './TopologyLayer'

interface MapTooltipProps {
  target: HoverTarget
  layout: NetworkLayout
  nodes: TopoNode[]
  edges: TopoEdge[]
  findingsById: Map<string, Finding>
  cutLink: string | null
  width: number
  height: number
}

const TIP_WIDTH = 268
const OFFSET = 26

export function MapTooltip({ target, layout, nodes, edges, findingsById, cutLink, width, height }: MapTooltipProps) {
  let at: Point | undefined
  let preferSide: -1 | 1 = 1
  let body = null

  if (target.kind === 'node') {
    const node = nodes.find((n) => n.id === target.id)
    at = layout.pos.get(target.id)
    // Open on the side away from the router's label.
    preferSide = layout.labelSide.get(target.id) === 1 ? -1 : 1
    if (node) body = <NodeTip node={node} />
  } else {
    const edge = edges.find((e) => e.id === target.id)
    const a = edge && layout.pos.get(edge.source)
    const b = edge && layout.pos.get(edge.target)
    if (edge && a && b) {
      at = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
      body = <LinkTip edge={edge} findingsById={findingsById} cut={cutLink === edge.id} />
    }
  }
  if (!at || !body) return null

  const fitsRight = at.x + OFFSET + TIP_WIDTH < width - 8
  const fitsLeft = at.x - OFFSET - TIP_WIDTH > 8
  const side = preferSide > 0 ? (fitsRight || !fitsLeft ? 1 : -1) : fitsLeft || !fitsRight ? -1 : 1
  const top = Math.min(Math.max(at.y, 70), height - 70)
  const style = side > 0 ? { left: at.x + OFFSET, top } : { left: at.x - OFFSET - TIP_WIDTH, top }

  return (
    <div className="map-tip" role="tooltip" style={{ ...style, width: TIP_WIDTH }}>
      {body}
    </div>
  )
}

function NodeTip({ node }: { node: TopoNode }) {
  return (
    <>
      <p className="tip-value">
        {fmtScore(node.weighted_risk_score)} <span>weighted risk</span>
      </p>
      <p className="tip-row">
        <StatusTag level={bandLevel(node.risk_band)} /> · {plural(node.finding_count, 'finding')} ·{' '}
        {fmtPct(node.compliance_pct)} compliant
      </p>
      <p className="tip-row tip-muted">
        {node.id} · {roleName(node.role)} · {node.site}
      </p>
      <p className="tip-row tip-muted">
        {node.model} · <span className="mono">{node.loopback}</span>
      </p>
      {node.is_spof && <p className="tip-row">Single-homed: one link failure isolates it.</p>}
    </>
  )
}

function LinkTip({ edge, findingsById, cut }: { edge: TopoEdge; findingsById: Map<string, Finding>; cut: boolean }) {
  const mtuMismatch = edge.mtu_a !== null && edge.mtu_b !== null && edge.mtu_a !== edge.mtu_b
  return (
    <>
      <p className="tip-value">
        {edge.id}{' '}
        <span>
          {edge.source} ↔ {edge.target}
        </span>
      </p>
      <p className="tip-row tip-muted">
        IGP metric {edge.igp_metric} · {edge.capacity_gbps} Gbps · MTU {edge.mtu_a ?? '?'} / {edge.mtu_b ?? '?'}
        {mtuMismatch && ' (mismatch)'}
      </p>
      {edge.finding_ids.map((id) => {
        const finding = findingsById.get(id)
        return finding ? (
          <p className="tip-row" key={id}>
            <StatusTag level={finding.severity} /> · {finding.rule_name}
          </p>
        ) : null
      })}
      <p className="tip-row tip-hint">{cut ? 'Click to restore the link' : 'Click to simulate a fiber cut'}</p>
    </>
  )
}
