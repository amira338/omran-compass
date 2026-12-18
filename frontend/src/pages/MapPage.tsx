import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import type * as GeoJSON from 'geojson'
import MapView, { type Basemap, type LngLat, type MapHandle } from '../features/map/MapView'
import { getParcelInfo, getZones, healthOnce, searchDistricts, type ParcelInfo } from '../api'
import { dimensionsText, edgeText, edgesOf } from '../features/map/geom'
import { fmt, specialZones } from '../features/agent/model'

interface District { name: string; name_en?: string | null; bbox: [number, number, number, number] }
const NO_POINTS: LngLat[] = []
const BASEMAPS: Record<Basemap, { label: string; credit: string }> = {
  imagery: { label: 'صورة جوية', credit: 'صور: Esri, Maxar, Earthstar Geographics · © OpenStreetMap contributors' },
  streets: { label: 'خريطة', credit: 'OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors' },
}

/** «استكشف الخريطة»: browse the city full screen, find a district, outline a parcel, then hand it to the analysis. */
export default function MapPage() {
  const navigate = useNavigate()
  const map = useRef<MapHandle>(null)
  const [basemap, setBasemap] = useState<Basemap>('imagery')
  const [offline, setOffline] = useState(false)
  const [zones, setZones] = useState<GeoJSON.FeatureCollection | null>(null)
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<District[] | null>(null)
  const [points, setPoints] = useState<LngLat[]>([])
  const [drawing, setDrawing] = useState(false)
  const [info, setInfo] = useState<ParcelInfo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const closed = !drawing && points.length >= 3

  useEffect(() => {
    healthOnce().then((h) => setOffline(Boolean(h?.offline)))
    getZones().then((fc) => setZones({ ...fc, features: fc.features.filter((f) => f.properties?.boundary !== 'city') }))
      .catch(() => setZones(null))
  }, [])

  const draft = useMemo<GeoJSON.Feature | null>(() => {
    if (!points.length) return null
    const ring = closed ? [...points, points[0]] : points
    return { type: 'Feature', properties: {}, geometry: closed ? { type: 'Polygon', coordinates: [ring] } : { type: 'LineString', coordinates: ring } }
  }, [points, closed])
  const labels = useMemo(() => edgesOf(closed ? points : points.length >= 2 ? [...points] : [])
    .slice(0, closed ? undefined : Math.max(points.length - 1, 0))
    .map((e) => ({ at: e.at, text: edgeText(e.length) })), [points, closed])

  const search = async (e: FormEvent) => {
    e.preventDefault()
    if (!query.trim()) return
    try { setHits(await searchDistricts(query.trim())) } catch (err) { setError(err instanceof Error ? err.message : String(err)) }
  }
  const start = () => {
    setPoints([]); setInfo(null); setError(null); setDrawing(true)
    if ((map.current?.getZoom() ?? 0) < 16) map.current?.zoomTo(17)
  }
  const finish = () => {
    if (points.length < 3) return
    setDrawing(false)
    getParcelInfo({ type: 'Polygon', coordinates: [[...points, points[0]]] }).then(setInfo).catch((err) => setError(String(err?.message ?? err)))
  }
  const zonesHere = specialZones(info)

  return (
    <div className="o-page o-mappage">
      <header className="o-top">
        <h1 className="o-crumb">استكشف الخريطة</h1>
        <form className="o-search" role="search" onSubmit={search}>
          <span aria-hidden="true">⌕</span>
          <input placeholder="ابحث عن حي" value={query} aria-label="اسم الحي" onChange={(e) => { setQuery(e.target.value); setHits(null) }} />
          {hits && (
            <div className="o-hits">
              {hits.length === 0 ? <div className="o-muted">لا يوجد حي بهذا الاسم في بيانات OpenStreetMap.</div>
                : hits.map((h) => (
                  <button key={h.name + h.bbox[0]} type="button" onClick={() => { map.current?.fitBounds(h.bbox, 17); setHits(null); setQuery(h.name) }}>
                    {h.name}{h.name_en && <span className="o-muted"> · {h.name_en}</span>}</button>))}
            </div>
          )}
        </form>
        <button type="button" className="o-btn ghost" onClick={start} disabled={drawing}>✎ حدّد القطعة</button>
      </header>
      <div className="o-mapfull">
        <MapView ref={map} basemap={basemap} draft={draft} vertices={drawing ? points : NO_POINTS} drawing={drawing}
          onMapClick={(c) => { if (drawing) setPoints((p) => [...p, c]) }} zones={zones} showZones labels={labels} />
        {drawing && (
          <div className="o-drawbar" role="status">
            <span>اضغط على أركان القطعة واحدًا تلو الآخر ({fmt(points.length)} نقاط)</span>
            <button type="button" className="o-btn sm" disabled={points.length < 3} onClick={finish}>إنهاء</button>
            <button type="button" className="o-btn ghost sm" disabled={!points.length} onClick={() => setPoints(points.slice(0, -1))}>تراجع</button>
            <button type="button" className="o-btn ghost sm" onClick={() => { setDrawing(false); setPoints([]) }}>إلغاء</button>
          </div>
        )}
        {closed && (
          <div className="o-card o-pad o-map-sheet" role="region" aria-label="القطعة المحددة">
            <b>القطعة المحددة</b>
            <div className="o-muted o-small">{[info?.district && `حي ${info.district.name}`, dimensionsText(points, info?.area_m2 ?? null)].filter(Boolean).join(' · ')}</div>
            {info && <div className="o-small">{zonesHere.length ? `داخل ${zonesHere.map((z) => z.name).join('، ')}` : 'خارج النطاقات الخاصة'}</div>}
            {error && <div className="o-note warn o-small">{error}</div>}
            <div className="o-row">
              <button type="button" className="o-btn" onClick={() => navigate('/analyze', { state: { points } })}>حلّل هذه القطعة ←</button>
              <button type="button" className="o-btn ghost sm" onClick={() => setPoints([])}>امسح</button>
            </div>
            <p className="o-muted o-small">الأطوال محسوبة من النقاط التي ضغطتها، فدقتها بدقة الرسم.</p>
          </div>
        )}
        {!offline && (
          <div className="o-basemap">
            {(Object.keys(BASEMAPS) as Basemap[]).map((k) => (
              <button key={k} type="button" className={k === basemap ? 'on' : ''} onClick={() => setBasemap(k)}>{BASEMAPS[k].label}</button>
            ))}
            <span className="o-credit">{BASEMAPS[basemap].credit}</span>
          </div>
        )}
      </div>
    </div>
  )
}
