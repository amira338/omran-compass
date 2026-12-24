import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { Map as MapLibreMap, Marker, Popup, type ExpressionSpecification, type GeoJSONSource,
  setWorkerUrl, type MapLayerMouseEvent, type MapMouseEvent, type StyleSpecification } from 'maplibre-gl'
import type * as GeoJSON from 'geojson'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { healthOnce } from '../../api'

// MapLibre 6 finds its worker next to its own file, which breaks once Vite bundles it:
// hand it the worker file explicitly (Vite serves it in dev and copies it into dist on build)
setWorkerUrl(workerUrl)

export type Basemap = 'imagery' | 'streets'
export type LngLat = [number, number]
type Bbox = [number, number, number, number]

/** An allowed-envelope polygon as the API returns it, plus the colour the page picked for it. */
export interface EnvelopeProps {
  kind: 'guide' | 'combined'
  guide_name: string
  height_m: number | null
  color: string
}

export interface MapViewProps {
  basemap: Basemap
  /** the parcel being drawn: a LineString while open, a Polygon once closed */
  draft?: GeoJSON.Feature | null
  vertices?: LngLat[]
  parcel?: GeoJSON.Feature[]
  envelopes?: GeoJSON.Feature<GeoJSON.Geometry, EnvelopeProps>[]
  drawing?: boolean
  onMapClick?: (p: LngLat) => void
  tooltip?: (p: EnvelopeProps) => string
  /** guide zones (GeoJSON from /api/zones); drawn dashed because their boundaries are not official */
  zones?: GeoJSON.FeatureCollection | null
  showZones?: boolean
  /** the what-if scenario drawn as a block (properties.height_m); envelopes fade while it shows */
  scenario?: GeoJSON.Feature | null
  /** small text tags pinned on the map (the parcel's edge lengths); HTML, so they work offline too */
  labels?: { at: LngLat; text: string }[]
}

export interface MapHandle {
  fitBounds: (bbox: Bbox, maxZoom?: number) => void
  flyTo: (o: { center: LngLat; zoom: number; pitch?: number; bearing?: number; duration?: number }) => void
  /** zoom in place, keeping the current centre; resets tilt so a parcel can be drawn */
  zoomTo: (zoom: number, duration?: number) => void
  getZoom: () => number
  /** the current view as a JPEG data URL (for the printable report); null if the canvas cannot be read */
  snapshot: () => string | null
  /** zoom one step in (+1) or out (-1) around the current centre */
  zoomBy: (delta: number) => void
  /** tilt the view (0 = from above) */
  setPitch: (pitch: number) => void
  getPitch: () => number
  /** the map's box changed size (e.g. shown again after being hidden) */
  resize: () => void
}

export const START = { center: [46.64, 24.72] as LngLat, zoom: 11.5 }
const DRAW_COLOR = '#ffd666'
const ZONE_COLOR = '#e09a2c' // ochre, from the brand palette
const ZONE_LAYERS = ['zones-fill', 'zones-line', 'zones-label']
const OFM = 'https://tiles.openfreemap.org'

const STYLES: Record<Basemap, string | StyleSpecification> = {
  // free OSM vector map, no key: https://openfreemap.org
  streets: `${OFM}/styles/liberty`,
  imagery: {
    version: 8,
    glyphs: `${OFM}/fonts/{fontstack}/{range}.pbf`,
    sources: {
      imagery: {
        type: 'raster', tileSize: 256, maxzoom: 19,
        tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
      },
    },
    layers: [{ id: 'imagery', type: 'raster', source: 'imagery' }],
  },
}

// OFFLINE=true on the server: a plain local background, no tiles, glyphs or sprites from any host
const OFFLINE_STYLE: StyleSpecification = {
  version: 8, sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#dcd6ca' } }],
}

// Arabic names first; MapLibre 6 shapes Arabic itself, no RTL plugin needed
const ARABIC_LABEL: ExpressionSpecification = ['coalesce', ['get', 'name:ar'], ['get', 'name'], ['get', 'name_en']]
function arabicLabels(_prev: StyleSpecification | undefined, next: StyleSpecification): StyleSpecification {
  return {
    ...next,
    layers: next.layers.map((l) => (l.type === 'symbol' && l.layout?.['text-field']
      ? { ...l, layout: { ...l.layout, 'text-field': ARABIC_LABEL } } : l)),
  }
}

const fc = (features: GeoJSON.Feature[] = []): GeoJSON.FeatureCollection => ({ type: 'FeatureCollection', features })
const ENVELOPE_LAYERS = ['envelopes-guide', 'envelopes-combined']
const ENVELOPE_OPACITY: Record<string, number> = { 'envelopes-guide': 0.47, 'envelopes-combined': 0.67 }
const SCENARIO_COLOR = '#a8643a' // clay

function addOverlays(map: MapLibreMap) {
  for (const id of ['zones', 'draft', 'vertices', 'parcel', 'envelopes', 'scenario']) map.addSource(id, { type: 'geojson', data: fc() })
  // zones first, so parcels and envelopes draw on top of them
  map.addLayer({ id: 'zones-fill', type: 'fill', source: 'zones', paint: { 'fill-color': ZONE_COLOR, 'fill-opacity': 0.18 } })
  map.addLayer({ id: 'zones-line', type: 'line', source: 'zones',
    paint: { 'line-color': ZONE_COLOR, 'line-width': 3, 'line-dasharray': [3, 2] } })
  // labels need glyphs from a font server: left out of the offline style
  if (map.getStyle().glyphs) map.addLayer({ id: 'zones-label', type: 'symbol', source: 'zones',
    layout: { 'text-field': ['get', 'name'], 'text-font': ['Noto Sans Regular'], 'text-size': 13, 'symbol-placement': 'point' },
    paint: { 'text-color': '#ffffff', 'text-halo-color': '#6b4a17', 'text-halo-width': 1.6 } })
  const height: ExpressionSpecification = ['coalesce', ['get', 'height_m'], 0.3]
  map.addLayer({ id: 'parcel-fill', type: 'fill', source: 'parcel', paint: { 'fill-color': '#ffffff', 'fill-opacity': 0.24 } })
  map.addLayer({ id: 'parcel-line', type: 'line', source: 'parcel', paint: { 'line-color': '#ffffff', 'line-width': 2 } })
  map.addLayer({ id: 'envelopes-base', type: 'line', source: 'envelopes',
    paint: { 'line-color': ['get', 'color'], 'line-width': 1.5 } })
  // the buildable outline left after the setbacks (the combined envelope's footprint), dashed on the ground
  map.addLayer({ id: 'envelopes-outline', type: 'line', source: 'envelopes', filter: ['==', ['get', 'kind'], 'combined'],
    paint: { 'line-color': '#ffffff', 'line-width': 2, 'line-dasharray': [2, 1.5] } })
  // the combined envelope first: it lies inside the taller guide envelopes, and drawn after them it would be hidden.
  // Its top is drawn 0.2 m higher so it does not flicker against a guide of the same height (the numbers do not change)
  map.addLayer({ id: 'envelopes-combined', type: 'fill-extrusion', source: 'envelopes', filter: ['==', ['get', 'kind'], 'combined'],
    paint: { 'fill-extrusion-color': ['get', 'color'], 'fill-extrusion-height': ['+', height, 0.2], 'fill-extrusion-opacity': 0.67 } })
  map.addLayer({ id: 'envelopes-guide', type: 'fill-extrusion', source: 'envelopes', filter: ['==', ['get', 'kind'], 'guide'],
    paint: { 'fill-extrusion-color': ['get', 'color'], 'fill-extrusion-height': height, 'fill-extrusion-opacity': 0.47 } })
  map.addLayer({ id: 'scenario-extrusion', type: 'fill-extrusion', source: 'scenario',
    paint: { 'fill-extrusion-color': SCENARIO_COLOR, 'fill-extrusion-height': height, 'fill-extrusion-opacity': 0.85 } })
  map.addLayer({ id: 'scenario-base', type: 'line', source: 'scenario',
    paint: { 'line-color': '#ffffff', 'line-width': 2, 'line-dasharray': [2, 1] } })
  map.addLayer({ id: 'draft-fill', type: 'fill', source: 'draft', filter: ['==', ['geometry-type'], 'Polygon'],
    paint: { 'fill-color': DRAW_COLOR, 'fill-opacity': 0.24 } })
  map.addLayer({ id: 'draft-line', type: 'line', source: 'draft', paint: { 'line-color': DRAW_COLOR, 'line-width': 2 } })
  map.addLayer({ id: 'vertices', type: 'circle', source: 'vertices',
    paint: { 'circle-radius': 4, 'circle-color': DRAW_COLOR, 'circle-stroke-color': '#000000', 'circle-stroke-width': 1 } })
}

const MapView = forwardRef<MapHandle, MapViewProps>(function MapView(props, ref) {
  const box = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MapLibreMap | null>(null)
  const latest = useRef(props)
  latest.current = props
  const offline = useRef(false)
  const [offlineShown, setOfflineShown] = useState(false)
  const [ready, setReady] = useState(false)
  const styleFor = (b: Basemap) => (offline.current ? OFFLINE_STYLE : STYLES[b])

  const sync = () => {
    const map = mapRef.current
    if (!map || !map.getSource('draft')) return
    const p = latest.current
    const set = (id: string, data: GeoJSON.FeatureCollection) => (map.getSource(id) as GeoJSONSource).setData(data)
    set('draft', fc(p.draft ? [p.draft] : []))
    set('vertices', fc((p.vertices ?? []).map((c) => ({ type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates: c } }))))
    set('parcel', fc(p.parcel))
    set('envelopes', fc(p.envelopes))
    set('zones', p.zones ?? fc())
    set('scenario', fc(p.scenario ? [p.scenario] : []))
    for (const id of ENVELOPE_LAYERS)
      map.setPaintProperty(id, 'fill-extrusion-opacity', p.scenario ? 0.18 : ENVELOPE_OPACITY[id])
    for (const id of ZONE_LAYERS) if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', p.showZones ? 'visible' : 'none')
  }

  useEffect(() => {
    let cancelled = false
    let cleanup = () => {}
    // ask the server first, so that in offline mode not a single tile request is made
    healthOnce().then((h) => {
      if (cancelled) return
      offline.current = Boolean(h?.offline)
      setOfflineShown(offline.current)
      cleanup = createMap()
    })
    return () => { cancelled = true; cleanup() }
  }, [])

  const createMap = () => {
    const map = new MapLibreMap({
      container: box.current!, style: styleFor(latest.current.basemap), transformStyle: arabicLabels,
      center: START.center, zoom: START.zoom, maxPitch: 70, attributionControl: false,
      canvasContextAttributes: { preserveDrawingBuffer: true }, // lets the report take a picture of the view
    })
    mapRef.current = map
    setReady(true)
    // overlays live outside the basemap style, so they are re-added whenever the style changes
    map.on('style.load', () => { addOverlays(map); sync() })
    map.on('click', (e: MapMouseEvent) => latest.current.onMapClick?.([e.lngLat.lng, e.lngLat.lat]))

    const popup = new Popup({ closeButton: false, closeOnClick: false, className: 'map-tip' })
    for (const id of ENVELOPE_LAYERS) {
      map.on('mousemove', id, (e: MapLayerMouseEvent) => {
        const f = e.features?.[0]
        const text = f && latest.current.tooltip?.(f.properties as EnvelopeProps)
        if (!text || latest.current.drawing) { popup.remove(); return }
        popup.setLngLat(e.lngLat).setText(text).addTo(map)
      })
      map.on('mouseleave', id, () => popup.remove())
    }
    return () => { popup.remove(); map.remove(); mapRef.current = null }
  }

  const shownBase = useRef(props.basemap)
  useEffect(() => {
    if (!mapRef.current || shownBase.current === props.basemap) return
    shownBase.current = props.basemap
    if (offline.current) return // one local background in offline mode
    // full reload (no diff) so 'style.load' fires and the overlays come back on the new basemap
    mapRef.current.setStyle(STYLES[props.basemap], { diff: false, transformStyle: arabicLabels })
  }, [props.basemap])
  const markers = useRef<Marker[]>([])
  useEffect(() => {
    const map = mapRef.current
    markers.current.forEach((m) => m.remove())
    markers.current = []
    if (!map) return
    for (const l of props.labels ?? []) {
      const el = document.createElement('div')
      el.className = 'map-edge'
      el.textContent = l.text
      markers.current.push(new Marker({ element: el }).setLngLat(l.at).addTo(map))
    }
  }, [props.labels, offlineShown, ready])
  useEffect(sync, [props.draft, props.vertices, props.parcel, props.envelopes, props.zones, props.showZones, props.scenario])
  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    if (props.drawing) map.doubleClickZoom.disable(); else map.doubleClickZoom.enable()
    map.getCanvas().style.cursor = props.drawing ? 'crosshair' : ''
  }, [props.drawing])

  useImperativeHandle(ref, () => ({
    fitBounds: (b, maxZoom = 17) => mapRef.current?.fitBounds([[b[0], b[1]], [b[2], b[3]]],
      { padding: 40, maxZoom, pitch: 0, bearing: 0, duration: 800 }),
    flyTo: ({ center, zoom, pitch = 0, bearing = 0, duration = 800 }) =>
      mapRef.current?.flyTo({ center, zoom, pitch, bearing, duration }),
    zoomTo: (zoom, duration = 600) => mapRef.current?.easeTo({ zoom, pitch: 0, bearing: 0, duration }),
    getZoom: () => mapRef.current?.getZoom() ?? START.zoom,
    snapshot: () => {
      try { return mapRef.current?.getCanvas().toDataURL('image/jpeg', 0.85) ?? null } catch { return null }
    },
    zoomBy: (delta) => { const m = mapRef.current; if (m) m.easeTo({ zoom: m.getZoom() + delta, duration: 300 }) },
    setPitch: (pitch) => mapRef.current?.easeTo({ pitch, duration: 600 }),
    getPitch: () => mapRef.current?.getPitch() ?? 0,
    resize: () => mapRef.current?.resize(),
  }), [])

  return (
    <>
      <div ref={box} className="map-canvas" />
      {offlineShown && <div className="offline-note" role="status">وضع بدون إنترنت: بدون خريطة أساس</div>}
    </>
  )
})

export default MapView
