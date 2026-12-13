import { useMemo, useState } from 'react'
import DeckGL from '@deck.gl/react'
import { BitmapLayer, GeoJsonLayer } from '@deck.gl/layers'
import { TileLayer } from '@deck.gl/geo-layers'
import { getEnvelope } from '../api/client'
import { Field, ProjectTypeSelect, VerdictTiles, typeLabel } from '../components/ui'

// brand-derived: palm green, ochre, slate; the combined envelope is Najdi clay
const GUIDE_COLORS = [[63, 107, 74], [201, 138, 46], [88, 98, 150], [134, 181, 141]]
const COMBINED_COLOR = [176, 96, 52]
const BASEMAPS = {
  imagery: { label: 'صورة جوية', maxZoom: 19,
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    credit: 'Esri, Maxar, Earthstar Geographics' },
  streets: { label: 'خريطة', maxZoom: 19,
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    credit: '© OpenStreetMap contributors' },
}

const makeBasemap = (key) => new TileLayer({
  id: `basemap-${key}`, data: BASEMAPS[key].url, minZoom: 0, maxZoom: BASEMAPS[key].maxZoom, tileSize: 256,
  renderSubLayers: (props) => {
    const [[w, s], [e, n]] = props.tile.boundingBox
    return new BitmapLayer(props, { data: null, image: props.data, bounds: [w, s, e, n] })
  },
})

function centroid(fc) {
  const ring = fc.features.find((f) => f.properties.kind === 'parcel').geometry.coordinates[0].slice(0, -1)
  const [x, y] = ring.reduce(([a, b], [c, d]) => [a + c, b + d], [0, 0])
  return [x / ring.length, y / ring.length]
}

const fmt = (n) => (n == null ? 'غير محدد' : Number(n).toLocaleString('ar-SA-u-nu-latn', { maximumFractionDigits: 1 }))

export default function EnvelopePage() {
  const [form, setForm] = useState({ parcel_id: 'P-001', project_type: 'residential', courtyard: 'no' })
  const [data, setData] = useState(null)
  const [hidden, setHidden] = useState({})
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const [base, setBase] = useState('imagery')
  const basemap = useMemo(() => makeBasemap(base), [base])
  const set = (k) => (v) => setForm({ ...form, [k]: v })

  const run = async (e) => {
    e.preventDefault()
    setError(null); setLoading(true)
    try {
      setData(await getEnvelope({ parcel_id: form.parcel_id.trim(), project_type: form.project_type,
        has_courtyard: form.courtyard === 'yes' }))
      setHidden({})
    } catch (err) { setError(err.message) } finally { setLoading(false) }
  }

  const envelopes = data ? data.features.filter((f) => f.properties.kind !== 'parcel') : []
  const guideList = envelopes.filter((f) => f.properties.kind === 'guide')
  const colorOf = (f) => f.properties.kind === 'combined'
    ? COMBINED_COLOR : GUIDE_COLORS[guideList.indexOf(f) % GUIDE_COLORS.length]
  const keyOf = (f) => f.properties.guide_id ?? 'combined'

  const layers = useMemo(() => {
    if (!data) return [basemap]
    const parcel = data.features.filter((f) => f.properties.kind === 'parcel')
    const visible = envelopes.filter((f) => !hidden[keyOf(f)])
    return [
      basemap,
      new GeoJsonLayer({ id: 'parcel', data: parcel, stroked: true, filled: true,
        getFillColor: [255, 255, 255, 60], getLineColor: [255, 255, 255], lineWidthMinPixels: 2 }),
      new GeoJsonLayer({ id: 'envelopes', data: visible, extruded: true, wireframe: true, pickable: true,
        getElevation: (f) => f.properties.height_m ?? 0.3,
        getFillColor: (f) => [...colorOf(f), f.properties.kind === 'combined' ? 170 : 120],
        getLineColor: (f) => colorOf(f),
        updateTriggers: { getFillColor: [hidden, data], getLineColor: [hidden, data] } }),
    ]
  }, [data, hidden, basemap])

  const view = data
    ? { longitude: centroid(data)[0], latitude: centroid(data)[1], zoom: 18.4, pitch: 55, bearing: 30 }
    : { longitude: 46.615, latitude: 24.698, zoom: 13.5, pitch: 0, bearing: 0 }

  const s = data?.summary
  return (
    <main className="page full">
      <div className="workspace">
        <aside className="panel">
          <form className="card stack" onSubmit={run}>
            <div className="card-title">القطعة والمشروع</div>
            <Field label="رقم القطعة"><input value={form.parcel_id} onChange={(e) => set('parcel_id')(e.target.value)} /></Field>
            <div className="grid-2">
              <Field label="نوع المشروع"><ProjectTypeSelect value={form.project_type} onChange={set('project_type')} /></Field>
              <Field label="فناء داخلي">
                <select value={form.courtyard} onChange={(e) => set('courtyard')(e.target.value)}>
                  <option value="no">لا</option><option value="yes">نعم</option>
                </select>
              </Field>
            </div>
            <button className="btn block" disabled={loading}>{loading ? 'جاري الحساب...' : 'احسب الغلاف'}</button>
            {error && <div className="alert bad">{error}</div>}
          </form>

          {s && (
            <>
              <div className="card">
                <div className="card-title">{s.parcel_id}<span className="badge plain">{typeLabel(s.project_type)}</span></div>
                <dl className="kv">
                  <dt>المساحة</dt><dd>{fmt(s.area_m2)} م²</dd>
                  <dt>عرض الشارع</dt><dd>{fmt(s.street_width_m)} م</dd>
                  <dt>الأدلة السارية</dt><dd>{guideList.length}</dd>
                </dl>
              </div>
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
        </aside>

        <section className="viewport">
          <DeckGL key={data ? s.parcel_id + s.project_type : 'idle'} initialViewState={view} controller layers={layers}
            getTooltip={({ object }) => object && object.properties.kind !== 'parcel' &&
              `${object.properties.guide_name}\nالارتفاع: ${fmt(object.properties.height_m)} م`} />
          {!data && <div className="empty"><div><b>اختر قطعة واحسب الغلاف</b><div className="muted">يظهر الغلاف المسموح لكل دليل، والغلاف المجمّع بالقيم الأشد</div></div></div>}
          {data && (
            <div className="overlay top">
              <b>كيف تقرأ العرض</b>
              <div className="muted">البني الطيني: الغلاف المجمّع (استرشادي). أخفِه لتقارن أغلفة الأدلة.<br />الدليل الذي لا يحدد ارتفاعاً يظهر مسطحاً.</div>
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
