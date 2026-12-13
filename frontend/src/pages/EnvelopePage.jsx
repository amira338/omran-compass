import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import DeckGL from '@deck.gl/react'
import { WebMercatorViewport } from '@deck.gl/core'
import { BitmapLayer, GeoJsonLayer, ScatterplotLayer } from '@deck.gl/layers'
import { TileLayer } from '@deck.gl/geo-layers'
import { getEnvelope, searchDistricts } from '../api/client'
import { Field, ProjectTypeSelect, VerdictTiles, typeLabel } from '../components/ui'

// brand-derived: clay, ochre, slate; the combined envelope is palm green
const GUIDE_COLORS = [[168, 100, 58], [201, 138, 46], [88, 98, 150], [150, 110, 160]]
const COMBINED_COLOR = [95, 181, 133]
const DRAW_COLOR = [255, 214, 102]
const BASEMAPS = {
  imagery: { label: 'صورة جوية', maxZoom: 19,
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    credit: 'صور: Esri, Maxar, Earthstar Geographics · الأحياء: © OpenStreetMap contributors' },
  streets: { label: 'خريطة', maxZoom: 19,
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    credit: '© OpenStreetMap contributors' },
}
const SIDES = [['N', 'شمال'], ['E', 'شرق'], ['S', 'جنوب'], ['W', 'غرب']]
const GEOPORTAL = 'https://mapservice.alriyadh.gov.sa/geoportal/geomap'
const START = { longitude: 46.64, latitude: 24.72, zoom: 11.5, pitch: 0, bearing: 0 }

const makeBasemap = (key) => new TileLayer({
  id: `basemap-${key}`, data: BASEMAPS[key].url, minZoom: 0, maxZoom: BASEMAPS[key].maxZoom, tileSize: 256,
  renderSubLayers: (props) => {
    const [[w, s], [e, n]] = props.tile.boundingBox
    return new BitmapLayer(props, { data: null, image: props.data, bounds: [w, s, e, n] })
  },
})

function centroidOf(ring) {
  const pts = ring.slice(0, -1)
  const [x, y] = pts.reduce(([a, b], [c, d]) => [a + c, b + d], [0, 0])
  return [x / pts.length, y / pts.length]
}

const fmt = (n) => (n == null ? 'غير محدد' : Number(n).toLocaleString('ar-SA-u-nu-latn', { maximumFractionDigits: 1 }))

export default function EnvelopePage() {
  const navigate = useNavigate()
  const [mode, setMode] = useState('draw') // draw: user's own parcel; sample: demo parcels
  const [form, setForm] = useState({ parcel_id: 'P-001', project_type: 'residential', courtyard: 'no',
    front_side: 'S', street_width_m: '' })
  const [points, setPoints] = useState([])   // vertices of the parcel being drawn (memory only)
  const [drawing, setDrawing] = useState(false)
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState(null)
  const [viewState, setViewState] = useState(START)
  const [data, setData] = useState(null)
  const [hidden, setHidden] = useState({})
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const [base, setBase] = useState('imagery')
  const basemap = useMemo(() => makeBasemap(base), [base])
  const set = (k) => (v) => setForm({ ...form, [k]: v })

  const closed = !drawing && points.length >= 3
  const polygon = closed ? { type: 'Polygon', coordinates: [[...points, points[0]]] } : null

  const flyTo = (bbox) => {
    const vp = new WebMercatorViewport({ width: 800, height: 600 })
    const { longitude, latitude, zoom } = vp.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { padding: 40 })
    setViewState({ longitude, latitude, zoom: Math.min(zoom, 17), pitch: 0, bearing: 0, transitionDuration: 800 })
  }

  const search = async (e) => {
    e.preventDefault()
    if (!query.trim()) return
    try { setHits(await searchDistricts(query.trim())) } catch (err) { setError(err.message) }
  }

  const startDrawing = () => {
    setPoints([]); setData(null); setError(null); setDrawing(true)
    if (viewState.zoom < 16) setViewState({ ...viewState, zoom: 17, pitch: 0, bearing: 0, transitionDuration: 600 })
  }
  const finishDrawing = () => { if (points.length >= 3) setDrawing(false) }

  const onMapClick = ({ coordinate }) => {
    if (!drawing || !coordinate) return
    setPoints((p) => [...p, coordinate])
  }

  const requestBody = () => {
    const common = { project_type: form.project_type, has_courtyard: form.courtyard === 'yes' }
    if (mode === 'sample') return { ...common, parcel_id: form.parcel_id.trim() }
    return { ...common, parcel_geometry: polygon, front_side: form.front_side,
      street_width_m: form.street_width_m ? Number(form.street_width_m) : null }
  }

  const run = async (e) => {
    e.preventDefault()
    if (mode === 'draw' && !polygon) { setError('ارسم حدود القطعة أولاً ثم اضغط «إنهاء الرسم».'); return }
    setError(null); setLoading(true)
    try {
      const res = await getEnvelope(requestBody())
      setData(res); setHidden({})
      const ring = res.features.find((f) => f.properties.kind === 'parcel').geometry.coordinates[0]
      const [longitude, latitude] = centroidOf(ring)
      setViewState({ longitude, latitude, zoom: 18.4, pitch: 55, bearing: 30, transitionDuration: 900 })
    } catch (err) { setError(err.message) } finally { setLoading(false) }
  }

  const envelopes = data ? data.features.filter((f) => f.properties.kind !== 'parcel') : []
  const guideList = envelopes.filter((f) => f.properties.kind === 'guide')
  const colorOf = (f) => f.properties.kind === 'combined'
    ? COMBINED_COLOR : GUIDE_COLORS[guideList.indexOf(f) % GUIDE_COLORS.length]
  const keyOf = (f) => f.properties.guide_id ?? 'combined'

  const layers = useMemo(() => {
    const out = [basemap]
    if (mode === 'draw' && points.length && !data) {
      const ring = closed ? [...points, points[0]] : points
      out.push(new GeoJsonLayer({ id: 'draft', data: { type: 'Feature', geometry: closed
        ? { type: 'Polygon', coordinates: [ring] } : { type: 'LineString', coordinates: ring } },
        stroked: true, filled: closed, getFillColor: [...DRAW_COLOR, 60], getLineColor: DRAW_COLOR, lineWidthMinPixels: 2 }))
      out.push(new ScatterplotLayer({ id: 'vertices', data: points, getPosition: (p) => p, getRadius: 4,
        radiusUnits: 'pixels', getFillColor: DRAW_COLOR, getLineColor: [0, 0, 0], stroked: true, lineWidthMinPixels: 1 }))
    }
    if (data) {
      const parcel = data.features.filter((f) => f.properties.kind === 'parcel')
      const visible = envelopes.filter((f) => !hidden[keyOf(f)])
      out.push(
        new GeoJsonLayer({ id: 'parcel', data: parcel, stroked: true, filled: true,
          getFillColor: [255, 255, 255, 60], getLineColor: [255, 255, 255], lineWidthMinPixels: 2 }),
        new GeoJsonLayer({ id: 'envelopes', data: visible, extruded: true, wireframe: true, pickable: true,
          getElevation: (f) => f.properties.height_m ?? 0.3,
          getFillColor: (f) => [...colorOf(f), f.properties.kind === 'combined' ? 170 : 120],
          getLineColor: (f) => colorOf(f),
          updateTriggers: { getFillColor: [hidden, data], getLineColor: [hidden, data] } }))
    }
    return out
  }, [data, hidden, basemap, points, drawing, mode])

  const s = data?.summary
  const district = s?.parcel?.district?.name
  return (
    <main className="page full">
      <div className="workspace">
        <aside className="panel">
          <div className="seg" role="tablist">
            <button type="button" className={mode === 'draw' ? 'on' : ''} onClick={() => { setMode('draw'); setData(null) }}>ارسم قطعتك</button>
            <button type="button" className={mode === 'sample' ? 'on' : ''} onClick={() => { setMode('sample'); setData(null); setDrawing(false) }}>قطع تجريبية</button>
          </div>

          {mode === 'draw' && (
            <div className="card stack">
              <div className="card-title">١. اذهب إلى الحي</div>
              <form className="search" onSubmit={search}>
                <input placeholder="اسم الحي، مثل: الخزامى" value={query} onChange={(e) => setQuery(e.target.value)} />
                <button className="btn">بحث</button>
              </form>
              {hits && (hits.length === 0
                ? <div className="muted">لا يوجد حي بهذا الاسم في بيانات OpenStreetMap.</div>
                : <div className="hits">{hits.map((h) => (
                    <button key={h.name + h.bbox[0]} type="button" onClick={() => { flyTo(h.bbox); setHits(null); setQuery(h.name) }}>
                      {h.name}{h.name_en && <span className="muted"> · {h.name_en}</span>}
                    </button>))}</div>)}
              <a className="muted link" href={GEOPORTAL} target="_blank" rel="noreferrer">
                تعرف رقم المخطط والقطعة؟ ابحث عنها في بوابة أمانة الرياض الرسمية ↗</a>
            </div>
          )}

          <form className="card stack" onSubmit={run}>
            {mode === 'draw' ? (
              <>
                <div className="card-title">٢. ارسم حدود القطعة</div>
                {!drawing && !closed && <button type="button" className="btn ghost block" onClick={startDrawing}>ابدأ الرسم</button>}
                {drawing && (
                  <>
                    <div className="alert info">اضغط على أركان القطعة على الخريطة واحداً تلو الآخر ({points.length} نقاط).</div>
                    <div className="grid-2">
                      <button type="button" className="btn" disabled={points.length < 3} onClick={finishDrawing}>إنهاء الرسم</button>
                      <button type="button" className="btn ghost" disabled={!points.length} onClick={() => setPoints(points.slice(0, -1))}>تراجع</button>
                    </div>
                  </>
                )}
                {closed && <button type="button" className="btn ghost block" onClick={startDrawing}>أعد الرسم</button>}
                <div className="grid-2">
                  <Field label="واجهة القطعة على الشارع">
                    <select value={form.front_side} onChange={(e) => set('front_side')(e.target.value)}>
                      {SIDES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                    </select>
                  </Field>
                  <Field label="عرض الشارع (م)">
                    <input type="number" min="0" placeholder="مثال: 20" value={form.street_width_m} onChange={(e) => set('street_width_m')(e.target.value)} />
                  </Field>
                </div>
              </>
            ) : (
              <>
                <div className="card-title">القطعة التجريبية</div>
                <Field label="رقم القطعة (P-001 / P-002 / P-003)"><input value={form.parcel_id} onChange={(e) => set('parcel_id')(e.target.value)} /></Field>
              </>
            )}
            <div className="grid-2">
              <Field label="نوع المشروع"><ProjectTypeSelect value={form.project_type} onChange={set('project_type')} /></Field>
              <Field label="فناء داخلي">
                <select value={form.courtyard} onChange={(e) => set('courtyard')(e.target.value)}>
                  <option value="no">لا</option><option value="yes">نعم</option>
                </select>
              </Field>
            </div>
            <button className="btn block" disabled={loading || drawing}>{loading ? 'جاري الحساب...' : 'احسب الغلاف'}</button>
            {error && <div className="alert bad">{error}</div>}
            {mode === 'draw' && <div className="muted">الرسم يبقى في متصفحك ويُرسل للتحليل فقط، ولا يُحفظ.</div>}
          </form>

          {s && (
            <>
              <div className="card">
                <div className="card-title">
                  {s.parcel_id === 'drawn' ? 'قطعتك' : `${s.parcel_id} (تجريبية)`}
                  <span className="badge plain">{typeLabel(s.project_type)}</span>
                </div>
                <dl className="kv">
                  <dt>الحي</dt><dd>{district ?? 'غير محدد'}</dd>
                  <dt>المساحة</dt><dd>{fmt(s.area_m2)} م²</dd>
                  <dt>عرض الشارع</dt><dd>{fmt(s.street_width_m)} م</dd>
                  <dt>الأدلة السارية</dt><dd>{guideList.length}</dd>
                </dl>
                <button type="button" className="btn ghost block" style={{ marginTop: '.6rem' }}
                  onClick={() => navigate('/analyze', { state: { request: requestBody(), label: s.parcel_id === 'drawn' ? `قطعتك${district ? ` في حي ${district}` : ''}` : s.parcel_id } })}>
                  التقرير الكامل بالمصادر</button>
              </div>
              {s.parcel?.approximate_zones?.length > 0 && (
                <div className="alert warn-box">
                  تحذير: القطعة وقعت داخل نطاق {s.parcel?.approximate_zones.join('، ')}. حدود هذا النطاق في العرض تقريبية وليست طبقة رسمية،
                  فتأكد من انطباق الدليل الخاص على القطعة من الهيئة الملكية لمدينة الرياض قبل الاعتماد عليه.
                </div>
              )}
              <div className="card">
                <div className="card-title">نتيجة المقارنة</div>
                <VerdictTiles counts={s.verdicts} />
              </div>
              <div className="card stack">
                <div className="card-title">الطبقات</div>
                {envelopes.map((f) => {
                  const p = f.properties, k = keyOf(f)
                  return (
                    <label key={k} className={`layer ${hidden[k] ? 'off' : ''}`}>
                      <input type="checkbox" checked={!hidden[k]} onChange={() => setHidden({ ...hidden, [k]: !hidden[k] })} />
                      <div>
                        <div><span className="swatch" style={{ background: `rgb(${colorOf(f).join(',')})` }} /><b>{p.guide_name}</b></div>
                        <div className="muted">الارتفاع {fmt(p.height_m)} م · المساحة القابلة للبناء {fmt(p.footprint_area_m2)} م²</div>
                        {p.notes.length > 0 && <ul>{p.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
                      </div>
                    </label>
                  )
                })}
              </div>
            </>
          )}
          <div className="muted data-note">
            حدود الأحياء حقيقية من OpenStreetMap. حدود نطاقات وادي حنيفة في هذا العرض تقريبية،
            والقطع التجريبية مرسومة للتوضيح. تحقق دائماً من بوابة الأمانة.
          </div>
        </aside>

        <section className={`viewport ${drawing ? 'drawing' : ''}`}>
          <DeckGL viewState={viewState} onViewStateChange={({ viewState: v }) => setViewState(v)}
            controller={{ doubleClickZoom: !drawing }} layers={layers} onClick={onMapClick}
            getCursor={({ isDragging }) => (drawing ? 'crosshair' : isDragging ? 'grabbing' : 'grab')}
            getTooltip={({ object }) => object?.properties && object.properties.kind !== 'parcel' &&
              `${object.properties.guide_name}\nالارتفاع: ${fmt(object.properties.height_m)} م`} />
          {!data && mode === 'sample' && <div className="empty"><div><b>اختر قطعة تجريبية واحسب الغلاف</b></div></div>}
          {data && (
            <div className="overlay top">
              <b>كيف تقرأ العرض</b>
              <div className="muted">الأخضر: الغلاف المجمّع (استرشادي). أخفِه لتقارن أغلفة الأدلة.<br />الدليل الذي لا يحدد ارتفاعاً يظهر مسطحاً.</div>
            </div>
          )}
          <div className="overlay basemap-switch">
            {Object.entries(BASEMAPS).map(([k, b]) => (
              <button key={k} type="button" className={k === base ? 'on' : ''} onClick={() => setBase(k)}>{b.label}</button>
            ))}
          </div>
          <div className="overlay bottom">{BASEMAPS[base].credit}</div>
        </section>
      </div>
    </main>
  )
}
