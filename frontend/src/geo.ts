import type { TopoEdge, TopoNode } from './types'

export type LatLng = [number, number]

export interface Point {
  x: number
  y: number
}

/** City centers for the sites named in inventory.csv. */
const SITE_COORDS: Record<string, LatLng> = {
  bengaluru: [12.9716, 77.5946],
  bangalore: [12.9716, 77.5946],
  hyderabad: [17.385, 78.4867],
  chennai: [13.0827, 80.2707],
}

/** South-west and north-east corners of the bundled basemap; the map can't be panned past them. */
export const BASEMAP_BOUNDS: [LatLng, LatLng] = [
  [4, 70],
  [23.4, 92],
]

/** Distance between routers that share a site, in screen pixels (constant at every zoom). */
export const DEVICE_SPACING = 64

export function siteAnchors(nodes: TopoNode[]): Map<string, LatLng> {
  const anchors = new Map<string, LatLng>()
  let unknown = 0
  for (const site of [...new Set(nodes.map((n) => n.site))].sort()) {
    const known = SITE_COORDS[site.trim().toLowerCase()]
    if (known) {
      anchors.set(site, known)
    } else {
      // No coordinates for this site: park it on a ring west of the backbone so it still renders.
      const angle = (unknown++ * Math.PI) / 3
      anchors.set(site, [15.2 + 1.6 * Math.sin(angle), 74.4 + 1.6 * Math.cos(angle)])
    }
  }
  return anchors
}

export interface PlacedSite {
  name: string
  anchor: Point
  devices: string[]
  /** Side for router labels: -1 left, 1 right, away from the middle of the backbone. */
  labelSide: -1 | 1
  /** Side for the site name: -1 above the routers, 1 below (whichever side has fewer links). */
  titleSide: -1 | 1
}

export interface NetworkLayout {
  sites: PlacedSite[]
  pos: Map<string, Point>
  labelSide: Map<string, -1 | 1>
}

/**
 * Places each site at its real location and stacks its routers in a short column there.
 * Routers whose inter-site links head north sit at the top of the column, which keeps
 * long-haul links from crossing the column itself.
 */
export function layoutNetwork(
  nodes: TopoNode[],
  edges: TopoEdge[],
  anchors: Map<string, LatLng>,
  project: (latLng: LatLng) => Point,
): NetworkLayout {
  const siteOf = new Map(nodes.map((n) => [n.id, n.site]))
  const screen = new Map<string, Point>()
  for (const [site, latLng] of anchors) screen.set(site, project(latLng))

  // Average vertical direction of each router's links to other sites (negative = north).
  const pulls = new Map<string, number[]>()
  const addPull = (id: string, dy: number) => {
    const list = pulls.get(id)
    if (list) list.push(dy)
    else pulls.set(id, [dy])
  }
  for (const edge of edges) {
    const siteA = siteOf.get(edge.source)
    const siteB = siteOf.get(edge.target)
    if (!siteA || !siteB || siteA === siteB) continue
    const a = screen.get(siteA)
    const b = screen.get(siteB)
    if (!a || !b) continue
    addPull(edge.source, b.y - a.y)
    addPull(edge.target, a.y - b.y)
  }
  const pull = (id: string) => {
    const list = pulls.get(id)
    return list ? list.reduce((sum, dy) => sum + dy, 0) / list.length : 0
  }

  const points = [...screen.values()]
  const centerX = points.reduce((sum, p) => sum + p.x, 0) / Math.max(points.length, 1)

  const sites: PlacedSite[] = []
  const pos = new Map<string, Point>()
  const labelSide = new Map<string, -1 | 1>()
  for (const [name, anchor] of screen) {
    const devices = nodes
      .filter((n) => n.site === name)
      .map((n) => n.id)
      .sort((a, b) => pull(a) - pull(b) || a.localeCompare(b))
    const side: -1 | 1 = points.length > 1 && anchor.x < centerX ? -1 : 1
    const sitePull = devices.reduce((sum, id) => sum + pull(id), 0)
    devices.forEach((id, i) => {
      pos.set(id, { x: anchor.x, y: anchor.y + (i - (devices.length - 1) / 2) * DEVICE_SPACING })
      labelSide.set(id, side)
    })
    sites.push({ name, anchor, devices, labelSide: side, titleSide: sitePull > 0 ? -1 : 1 })
  }
  return { sites, pos, labelSide }
}
