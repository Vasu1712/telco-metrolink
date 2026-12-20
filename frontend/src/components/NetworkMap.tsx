import L from 'leaflet'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { BASEMAP_BOUNDS, layoutNetwork, siteAnchors } from '../geo'
import type { Level } from '../severity'
import type { Finding, Focus, Topology } from '../types'
import { MapTooltip } from './MapTooltip'
import { StatusTag } from './Status'
import { TopologyLayer, type HoverTarget } from './TopologyLayer'

interface NetworkMapProps {
  topology: Topology
  findingsById: Map<string, Finding>
  linkSeverity: Map<string, Level>
  selectedDevice: string | null
  cutLink: string | null
  isolated: Set<string>
  focus: Focus | null
  onSelectDevice: (id: string) => void
  onCutLink: (id: string) => void
  /** Floating card in the top-left corner (the what-if simulator). */
  children?: ReactNode
}

/** Bumps a counter whenever the map moves, zooms or resizes (at most once per frame). */
function useMapVersion(map: L.Map | null): number {
  const [version, setVersion] = useState(0)
  useEffect(() => {
    if (!map) return
    let frame = 0
    const bump = () => {
      if (frame) return
      frame = requestAnimationFrame(() => {
        frame = 0
        setVersion((v) => v + 1)
      })
    }
    map.on('move zoom viewreset resize', bump)
    return () => {
      map.off('move zoom viewreset resize', bump)
      cancelAnimationFrame(frame)
    }
  }, [map])
  return version
}

export function NetworkMap({
  topology,
  findingsById,
  linkSeverity,
  selectedDevice,
  cutLink,
  isolated,
  focus,
  onSelectDevice,
  onCutLink,
  children,
}: NetworkMapProps) {
  const canvasRef = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<L.Map | null>(null)
  const [hover, setHover] = useState<HoverTarget | null>(null)
  const userMoved = useRef(false)
  const version = useMapVersion(map)
  const anchors = useMemo(() => siteAnchors(topology.nodes), [topology.nodes])

  const fitBackbone = useCallback(
    (m: L.Map) => {
      const points = [...anchors.values()]
      if (points.length === 0) return
      const wide = m.getSize().x >= 760
      m.setMinZoom(3)
      m.fitBounds(L.latLngBounds(points), {
        // Leave room for router labels, site names, the what-if card (top left) and the legend.
        paddingTopLeft: [wide ? 370 : 110, wide ? 100 : 170],
        paddingBottomRight: [wide ? 150 : 110, 100],
        maxZoom: 8,
        animate: false,
      })
      // One step of zoom-out headroom, but never so far that the basemap's edges show.
      m.setMinZoom(m.getZoom() - 1)
    },
    [anchors],
  )

  useEffect(() => {
    const el = canvasRef.current
    if (!el) return
    const m = L.map(el, {
      zoomControl: false,
      // Leaflet animates zoom with a CSS transform the SVG overlay can't follow, so zoom snaps.
      zoomAnimation: false,
      zoomSnap: 0.25,
      zoomDelta: 0.5,
      wheelPxPerZoomLevel: 120,
      maxZoom: 9,
      maxBounds: L.latLngBounds(BASEMAP_BOUNDS),
      maxBoundsViscosity: 1,
    })
    m.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>')
    let removed = false
    void import('../basemap').then(({ addBasemap }) => {
      if (!removed) addBasemap(m)
    })
    fitBackbone(m)

    // Keep the backbone fitted on resize until the user pans or zooms.
    const markMoved = () => {
      userMoved.current = true
    }
    m.on('dragstart', markMoved)
    el.addEventListener('wheel', markMoved, { passive: true })
    const resize = new ResizeObserver(() => {
      m.invalidateSize({ animate: false })
      if (!userMoved.current) fitBackbone(m)
    })
    resize.observe(el)
    setMap(m)

    return () => {
      removed = true
      resize.disconnect()
      el.removeEventListener('wheel', markMoved)
      m.remove()
      setMap(null)
    }
  }, [fitBackbone])

  // Re-project on every view change: `version` is a dependency on purpose.
  const layout = useMemo(
    () =>
      map
        ? layoutNetwork(topology.nodes, topology.edges, anchors, (latLng) => map.latLngToContainerPoint(latLng))
        : null,
    [map, version, topology, anchors],
  )
  const size = map?.getSize()

  const zoomBy = (delta: number) => {
    if (!map) return
    userMoved.current = true
    map.setZoom(map.getZoom() + delta)
  }
  const refit = () => {
    if (!map) return
    userMoved.current = false
    fitBackbone(map)
  }

  return (
    <div className="map-wrap">
      <div ref={canvasRef} className="map-canvas" />
      {layout && (
        <TopologyLayer
          layout={layout}
          nodes={topology.nodes}
          edges={topology.edges}
          linkSeverity={linkSeverity}
          selectedDevice={selectedDevice}
          cutLink={cutLink}
          isolated={isolated}
          focus={focus}
          hover={hover}
          onHover={setHover}
          onSelectDevice={onSelectDevice}
          onCutLink={onCutLink}
        />
      )}
      {layout && hover && size && (
        <MapTooltip
          target={hover}
          layout={layout}
          nodes={topology.nodes}
          edges={topology.edges}
          findingsById={findingsById}
          cutLink={cutLink}
          width={size.x}
          height={size.y}
        />
      )}
      <div className="map-float">{children}</div>
      <Legend />
      <div className="map-controls" role="group" aria-label="Map view">
        <button type="button" onClick={() => zoomBy(0.5)} aria-label="Zoom in">
          +
        </button>
        <button type="button" onClick={() => zoomBy(-0.5)} aria-label="Zoom out">
          −
        </button>
        <button type="button" onClick={refit} aria-label="Fit the backbone in view" title="Fit the backbone">
          <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
            <path d="M1 5V1h4M9 1h4v4M13 9v4H9M5 13H1V9" />
          </svg>
        </button>
      </div>
    </div>
  )
}

const LEGEND_LEVELS: Level[] = ['critical', 'high', 'medium', 'low', 'ok']

function Legend() {
  return (
    <div className="legend" aria-label="Legend">
      <div className="legend-group">
        <span className="legend-title">Router risk</span>
        <div className="legend-items">
          {LEGEND_LEVELS.map((level) => (
            <StatusTag key={level} level={level} />
          ))}
        </div>
      </div>
      <div className="legend-group">
        <span className="legend-title">Links</span>
        <div className="legend-items">
          <span className="legend-line">
            <svg width="20" height="8" aria-hidden="true">
              <line x1="1" y1="4" x2="19" y2="4" className="legend-link" />
            </svg>
            OK
          </span>
          <span className="legend-line lvl-high">
            <svg width="20" height="8" aria-hidden="true">
              <line x1="1" y1="4" x2="19" y2="4" className="legend-link issue" />
            </svg>
            Has a finding
          </span>
          <span className="legend-line">
            <svg width="20" height="8" aria-hidden="true">
              <line x1="1" y1="4" x2="19" y2="4" className="legend-link cut" />
            </svg>
            Cut
          </span>
        </div>
      </div>
      <p className="legend-hint">Click a router to focus it, or a link to simulate a cut.</p>
    </div>
  )
}
