import type { FeatureCollection, Geometry } from 'geojson'
import L from 'leaflet'
import southAsia from './data/south-asia.geo.json'

// The basemap ships with the app: no tile server, API key or internet access is needed,
// so the map renders the same inside a management network as on a laptop. This module is
// loaded lazily so the boundary data doesn't hold up the first paint.
//
// Source: Natural Earth 1:10m admin-1 states and provinces (public domain), built with
//   mapshaper ne_10m_admin_1_states_provinces.shp \
//     -filter '["IND","LKA","BGD","MDV"].indexOf(adm0_a3) > -1' \
//     -clip bbox=70,4,92,23.4 \
//     -each 'kind = adm0_a3 === "IND" ? "state" : "country",
//            key = adm0_a3 === "IND" ? "IND:" + name : adm0_a3,
//            label = adm0_a3 === "IND" ? name : admin' \
//     -dissolve key copy-fields=kind,label \
//     -simplify interval=1200 keep-shapes -clean -filter-fields kind,label \
//     -o format=geojson precision=0.001 south-asia.geo.json
// Indian states keep their borders; neighboring countries are single shapes. The clip box
// (BASEMAP_BOUNDS in geo.ts) keeps the data to peninsular India and away from disputed boundaries.

interface BasemapProps {
  kind: 'state' | 'country'
  label: string
}

const BASEMAP = southAsia as FeatureCollection<Geometry, BasemapProps>

export function addBasemap(map: L.Map): L.GeoJSON {
  // Draw a full screen beyond each edge so dragging never reveals undrawn land.
  const renderer = L.svg({ padding: 1 })
  return L.geoJSON(BASEMAP, {
    interactive: false,
    attribution: 'Boundaries: <a href="https://www.naturalearthdata.com/">Natural Earth</a>',
    style: (feature) => ({
      renderer,
      className: feature?.properties.kind === 'state' ? 'land' : 'land land-neighbor',
      weight: 0.8,
      opacity: 1,
      fillOpacity: 1,
    }),
  }).addTo(map)
}
