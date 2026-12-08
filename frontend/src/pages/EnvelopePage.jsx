import { useMemo, useState } from 'react'
import DeckGL from '@deck.gl/react'
import { GeoJsonLayer } from '@deck.gl/layers'
import { getEnvelope } from '../api/client'

const GUIDE_COLORS = [[30, 120, 200], [220, 120, 30], [120, 60, 180], [40, 160, 90]]

function centroid(fc) {
  const parcel = fc.features.find((f) => f.properties.kind === 'parcel')
  const ring = parcel.geometry.coordinates[0]
  const [x, y] = ring.reduce(([a, b], [c, d]) => [a + c, b + d], [0, 0])
  return [x / ring.length, y / ring.length]
}

export default function EnvelopePage() {
  const [parcelId, setParcelId] = useState('P-001')
  const [type, setType] = useState('residential')
  const [courtyard, setCourtyard] = useState('no')
  const [data, setData] = useState(null)
  const [hidden, setHidden] = useState({})
  const [error, setError] = useState(null)

  const run = async () => {
    setError(null)
    try {
      setData(await getEnvelope({ parcel_id: parcelId, project_type: type, has_courtyard: courtyard === 'yes' }))
    } catch (e) { setError(e.message) }
  }

  const guides = data ? data.features.filter((f) => f.properties.kind !== 'parcel') : []
  const colorOf = (f) => f.properties.kind === 'combined'
    ? [200, 30, 60] : GUIDE_COLORS[guides.indexOf(f) % GUIDE_COLORS.length]

  const layers = useMemo(() => {
    if (!data) return []
    const parcel = data.features.filter((f) => f.properties.kind === 'parcel')
    const visible = guides.filter((f) => !hidden[f.properties.guide_id ?? 'combined'])
    return [
      new GeoJsonLayer({ id: 'parcel', data: parcel, stroked: true, filled: true,
        getFillColor: [200, 200, 200, 80], getLineColor: [60, 60, 60], lineWidthMinPixels: 2 }),
      new GeoJsonLayer({ id: 'envelopes', data: visible, extruded: true, wireframe: true, pickable: true,
        getElevation: (f) => f.properties.height_m ?? 0.3,
        getFillColor: (f) => [...colorOf(f), f.properties.kind === 'combined' ? 170 : 70],
        getLineColor: (f) => colorOf(f),
        updateTriggers: { getFillColor: [hidden], getLineColor: [hidden] } }),
    ]
  }, [data, hidden])

  const view = data ? { longitude: centroid(data)[0], latitude: centroid(data)[1], zoom: 18.3, pitch: 55, bearing: 25 } : null

  return (
    <section>
      <h2>الغلاف المسموح ثلاثي الأبعاد</h2>
      <div className="row">
        <label>رقم القطعة <input value={parcelId} onChange={(e) => setParcelId(e.target.value)} /></label>
        <label>نوع المشروع
          <select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="residential">سكني</option><option value="commercial">تجاري</option><option value="mixed">مختلط</option>
          </select>
        </label>
        <label>فناء داخلي
          <select value={courtyard} onChange={(e) => setCourtyard(e.target.value)}>
            <option value="no">لا</option><option value="yes">نعم</option>
          </select>
        </label>
        <button onClick={run}>عرض الغلاف</button>
      </div>
      {error && <p className="error">{error}</p>}
      {data && (
        <div className="envelope-layout">
          <div className="map3d">
            <DeckGL initialViewState={view} controller layers={layers}
              getTooltip={({ object }) => object && object.properties.kind !== 'parcel' &&
                `${object.properties.guide_name}\nالارتفاع: ${object.properties.height_m ?? 'غير محدد'} م`} />
          </div>
          <aside>
            {guides.map((f) => {
              const p = f.properties, key = p.guide_id ?? 'combined'
              return (
                <div key={key} className="legend-item">
                  <label>
                    <input type="checkbox" checked={!hidden[key]} onChange={() => setHidden({ ...hidden, [key]: !hidden[key] })} />
                    <span className="swatch" style={{ background: `rgb(${colorOf(f).join(',')})` }} />
                    <b>{p.guide_name}</b>
                  </label>
                  <div>الارتفاع: {p.height_m ?? 'غير محدد'} م · مساحة المنطقة القابلة للبناء: {p.footprint_area_m2} م²</div>
                  <ul>{p.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
                </div>
              )
            })}
            <p className="muted">الغلاف المجمّع (بالأحمر) يغطي أغلفة الأدلة عند تطابقها؛ أخفه من المربع لتقارن بينها.
              الأدلة اللي ما تحدد ارتفاع تظهر كمساحة مسطحة.</p>
            <p className="muted">{data.disclaimer}</p>
          </aside>
        </div>
      )}
    </section>
  )
}
