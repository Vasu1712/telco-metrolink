import type { KeyboardEvent } from 'react'
import type { NetworkLayout, PlacedSite, Point } from '../geo'
import { fmtScore, plural } from '../format'
import { bandLevel, LEVEL_LABEL, type Level } from '../severity'
import type { Focus, TopoEdge, TopoNode } from '../types'
import { GlyphShape } from './Status'

export interface HoverTarget {
  kind: 'node' | 'link'
  id: string
}

interface TopologyLayerProps {
  layout: NetworkLayout
  nodes: TopoNode[]
  edges: TopoEdge[]
  /** Worst finding severity per link id, for links that have findings. */
  linkSeverity: Map<string, Level>
  selectedDevice: string | null
  cutLink: string | null
  isolated: Set<string>
  focus: Focus | null
  hover: HoverTarget | null
  onHover: (target: HoverTarget | null) => void
  onSelectDevice: (id: string) => void
  onCutLink: (id: string) => void
}

const DOT_RADIUS = 9
/** Router labels start just outside the site outline (DOT_RADIUS + 8). */
const LABEL_GAP = 24

const cx = (...names: (string | false | null | undefined)[]) => names.filter(Boolean).join(' ')

function onActivate(action: () => void) {
  return (event: KeyboardEvent) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      action()
    }
  }
}

export function TopologyLayer({
  layout,
  nodes,
  edges,
  linkSeverity,
  selectedDevice,
  cutLink,
  isolated,
  focus,
  hover,
  onHover,
  onSelectDevice,
  onCutLink,
}: TopologyLayerProps) {
  const focusDevices = focus ? new Set(focus.devices) : null
  const focusLinks = focus ? new Set(focus.links) : null

  return (
    <svg className="topo" aria-label="Backbone topology" role="group">
      <g>
        {layout.sites.map((site) => (
          <SiteMark
            key={site.name}
            site={site}
            pos={layout.pos}
            dim={focusDevices !== null && !site.devices.some((id) => focusDevices.has(id))}
          />
        ))}
      </g>
      <g>
        {edges.map((edge) => {
          const a = layout.pos.get(edge.source)
          const b = layout.pos.get(edge.target)
          if (!a || !b) return null
          const hovered = hover?.kind === 'link' && hover.id === edge.id
          return (
            <LinkMark
              key={edge.id}
              edge={edge}
              a={a}
              b={b}
              severity={linkSeverity.get(edge.id) ?? null}
              cut={cutLink === edge.id}
              dim={focusLinks !== null && !focusLinks.has(edge.id) && !hovered}
              emphasized={hovered || (focusLinks?.has(edge.id) ?? false)}
              onHover={onHover}
              onCut={onCutLink}
            />
          )
        })}
      </g>
      <g>
        {nodes.map((node) => {
          const p = layout.pos.get(node.id)
          if (!p) return null
          return (
            <NodeMark
              key={node.id}
              node={node}
              p={p}
              side={layout.labelSide.get(node.id) ?? 1}
              selected={selectedDevice === node.id}
              isolated={isolated.has(node.id)}
              dim={focusDevices !== null && !focusDevices.has(node.id)}
              onHover={onHover}
              onSelect={onSelectDevice}
            />
          )
        })}
      </g>
    </svg>
  )
}

function SiteMark({ site, pos, dim }: { site: PlacedSite; pos: Map<string, Point>; dim: boolean }) {
  const ys = site.devices.map((id) => pos.get(id)?.y ?? site.anchor.y)
  const top = Math.min(...ys)
  const bottom = Math.max(...ys)
  const pad = DOT_RADIUS + 8
  const titleY = site.titleSide < 0 ? top - pad - 8 : bottom + pad + 16
  return (
    <g className={cx('site', dim && 'dim')}>
      <rect
        className="site-box"
        x={site.anchor.x - pad}
        y={top - pad}
        width={pad * 2}
        height={bottom - top + pad * 2}
        rx={pad}
      />
      <text className="site-name" x={site.anchor.x} y={titleY} textAnchor="middle">
        {site.name}
      </text>
    </g>
  )
}

interface LinkMarkProps {
  edge: TopoEdge
  a: Point
  b: Point
  severity: Level | null
  cut: boolean
  dim: boolean
  emphasized: boolean
  onHover: (target: HoverTarget | null) => void
  onCut: (id: string) => void
}

function LinkMark({ edge, a, b, severity, cut, dim, emphasized, onHover, onCut }: LinkMarkProps) {
  const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
  const target: HoverTarget = { kind: 'link', id: edge.id }
  const description = [
    `Link ${edge.id}, ${edge.source} to ${edge.target}`,
    severity && `${LEVEL_LABEL[severity]} finding`,
    cut ? 'cut in the what-if simulation, activate to restore' : 'activate to simulate a cut',
  ]
    .filter(Boolean)
    .join(', ')

  return (
    <g
      className={cx('link', severity && `issue lvl-${severity}`, cut && 'cut', dim && 'dim', emphasized && 'emph')}
      role="button"
      tabIndex={0}
      aria-label={description}
      aria-pressed={cut}
      onPointerEnter={() => onHover(target)}
      onPointerLeave={() => onHover(null)}
      onFocus={() => onHover(target)}
      onBlur={() => onHover(null)}
      onClick={() => onCut(edge.id)}
      onKeyDown={onActivate(() => onCut(edge.id))}
    >
      <line className="link-hit" x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
      <line className="link-line" x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
      <g transform={`translate(${mid.x} ${mid.y})`}>
        {cut ? (
          <>
            <circle className="cut-marker" r={7} />
            <path className="cut-cross" d="M-3-3 3 3M3-3-3 3" />
            <text className="link-label" x={11} y={4}>
              {edge.id} cut
            </text>
          </>
        ) : severity ? (
          <>
            <g className={`glyph lvl-${severity}`} transform="translate(-14 -5)">
              <GlyphShape level={severity} />
            </g>
            <text className="link-label" x={-1} y={4}>
              {edge.id}
            </text>
          </>
        ) : (
          <text className="link-label" y={4} textAnchor="middle">
            {edge.id}
          </text>
        )}
      </g>
    </g>
  )
}

interface NodeMarkProps {
  node: TopoNode
  p: Point
  side: -1 | 1
  selected: boolean
  isolated: boolean
  dim: boolean
  onHover: (target: HoverTarget | null) => void
  onSelect: (id: string) => void
}

function NodeMark({ node, p, side, selected, isolated, dim, onHover, onSelect }: NodeMarkProps) {
  const level = bandLevel(node.risk_band)
  const anchor = side > 0 ? 'start' : 'end'
  const target: HoverTarget = { kind: 'node', id: node.id }
  const tags = [
    node.is_spof ? { text: 'SPOF', tone: 'ink' } : null,
    isolated ? { text: 'ISOLATED', tone: 'critical' } : null,
  ].filter((t) => t !== null)
  const description = [
    `${node.id}, ${LEVEL_LABEL[level]} risk ${fmtScore(node.weighted_risk_score)}`,
    plural(node.finding_count, 'finding'),
    node.is_spof && 'single point of failure',
    isolated && 'isolated in the what-if simulation',
  ]
    .filter(Boolean)
    .join(', ')

  // Tags sit under the label, growing away from the dot.
  let cursor = LABEL_GAP
  const placedTags = tags.map((tag) => {
    const width = tag.text.length * 6.2 + 10
    const x = side > 0 ? cursor : -cursor - width
    cursor += width + 4
    return { ...tag, x, width }
  })

  return (
    <g
      className={cx('node', `lvl-${level}`, selected && 'selected', isolated && 'isolated', dim && 'dim')}
      transform={`translate(${p.x} ${p.y})`}
      role="button"
      tabIndex={0}
      aria-label={description}
      aria-pressed={selected}
      onPointerEnter={() => onHover(target)}
      onPointerLeave={() => onHover(null)}
      onFocus={() => onHover(target)}
      onBlur={() => onHover(null)}
      onClick={() => onSelect(node.id)}
      onKeyDown={onActivate(() => onSelect(node.id))}
    >
      {/* Hit areas: the dot and the label only, so a short link between two routers at the
          same site stays clickable in the gap between them. */}
      <circle className="node-hit" r={16} />
      <rect
        className="node-hit"
        x={side > 0 ? LABEL_GAP - 6 : -LABEL_GAP + 6 - 92}
        y={-16}
        width={92}
        height={placedTags.length ? 52 : 34}
      />
      <circle className="node-halo" r={DOT_RADIUS + 6} />
      <circle className="node-dot" r={DOT_RADIUS} />
      <text className="node-name" x={side * LABEL_GAP} y={-1} textAnchor={anchor}>
        {node.id}
      </text>
      <g className={`glyph lvl-${level}`} transform={`translate(${side > 0 ? LABEL_GAP : -LABEL_GAP - 10} 4.5)`}>
        <GlyphShape level={level} />
      </g>
      <text className="node-band" x={side * (LABEL_GAP + 13)} y={13} textAnchor={anchor}>
        {LEVEL_LABEL[level]}
      </text>
      {placedTags.map((tag) => (
        <g key={tag.text} className={`tag tag-${tag.tone}`} transform={`translate(${tag.x} 20)`}>
          <rect width={tag.width} height={14} rx={3} />
          <text x={tag.width / 2} y={10.5} textAnchor="middle">
            {tag.text}
          </text>
        </g>
      ))}
    </g>
  )
}
