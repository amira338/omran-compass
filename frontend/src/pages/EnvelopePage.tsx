import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import type * as GeoJSON from 'geojson'
import MapView, { type Basemap, type EnvelopeProps, type LngLat, type MapHandle } from '../features/map/MapView'
import ProjectForm from '../features/project-form/ProjectForm'
import ParcelInfoCard from '../features/parcel/ParcelInfoCard'
import ResultsPanel from '../features/results/ResultsPanel'
import WhatIfPanel from '../features/whatif/WhatIfPanel'
import { useCompliance } from '../features/results/useCompliance'
import type { CheckRequest } from '../api/check'
import { getParcelInfo, getZones, type ParcelInfo } from '../api/parcel'
import { EXAMPLE_P002, toDraft, toNumber, useProjectInput, type Draft, type LandUse } from '../features/project-form/useProjectInput'
import { getEnvelope, searchDistricts } from '../api/client'
import { Field, ProjectTypeSelect, VerdictTiles, typeLabel } from '../components/ui'
import { setReport, type ReportData } from '../features/report/reportStore'
import { ReportView } from './ReportPage'

// --- API shapes (backend/app/api/envelope_route.py, routes.py) --------------------------------
type RGB = [number, number, number]
type Side = 'N' | 'E' | 'S' | 'W'
interface District { name: string; name_en?: string | null; bbox: [number, number, number, number] }
interface ParcelProps { kind: 'parcel'; area_m2: number; front_side: Side }
interface GuideEnvelopeProps {
  kind: 'guide' | 'combined'
  guide_id?: string
  guide_name: string
  height_m: number | null
  footprint_area_m2: number
  notes: string[]
}
type EnvelopeFeature = GeoJSON.Feature<GeoJSON.Polygon | GeoJSON.MultiPolygon, ParcelProps | GuideEnvelopeProps>
interface EnvelopeResponse {
  features: EnvelopeFeature[]
  summary: {
    parcel_id: string
    project_type: LandUse
    area_m2: number
    street_width_m: number | null
    verdicts: Record<string, number>
    parcel?: { district?: { name: string } | null; approximate_zones?: string[] }
  }
}
const isParcel = (f: EnvelopeFeature): f is GeoJSON.Feature<GeoJSON.Polygon, ParcelProps> => f.properties.kind === 'parcel'
type GuideFeature = GeoJSON.Feature<GeoJSON.Polygon | GeoJSON.MultiPolygon, GuideEnvelopeProps>

// brand-derived: clay, ochre, slate; the combined envelope is palm green
const GUIDE_COLORS: RGB[] = [[168, 100, 58], [201, 138, 46], [88, 98, 150], [150, 110, 160]]
const COMBINED_COLOR: RGB = [95, 181, 133]
const BASEMAPS: Record<Basemap, { label: string; credit: string }> = {
  imagery: { label: 'صورة جوية',
    credit: 'صور: Esri, Maxar, Earthstar Geographics · الأحياء: © OpenStreetMap contributors' },
  streets: { label: 'خريطة',
    credit: 'OpenFreeMap · © OpenMapTiles · بيانات © OpenStreetMap contributors' },
}
const NO_POINTS: LngLat[] = []
const SIDES: [Side, string][] = [['N', 'شمال'], ['E', 'شرق'], ['S', 'جنوب'], ['W', 'غرب']]
const GEOPORTAL = 'https://mapservice.alriyadh.gov.sa/geoportal/geomap'

// the ready-made demo (docs/demo.md): demo parcel P-002 inside Wadi Hanifa T5.2, values chosen so the check shows
// all three states: a side setback of 1 m breaks the ministry guide (conflict), the ground-floor level 0.5 m breaks
// a Wadi Hanifa limit whose zone boundary is approximate (uncertain), the rest complies. What-if: side 2.5 m fixes it.
const DEMO_PARCEL = 'P-002'
const DEMO_PROJECT: Partial<Draft> = { land_use: 'residential', building_height_m: '8', floors: '2', setback_front: '8',
  setback_side: '1', setback_rear: '3', built_footprint_m2: '1500', total_floor_area_m2: '3000', units_count: '12',
  parking_spaces: '24', street_width_m: '', avg_unit_area_m2: '150', ground_floor_level_m: '0.5', has_courtyard: 'no' }

function centroidOf(ring: number[][]): LngLat {
  const pts = ring.slice(0, -1)
  const [x, y] = pts.reduce(([a, b], [c, d]) => [a + c, b + d], [0, 0])
  return [x / pts.length, y / pts.length]
}

const fmt = (n: number | null | undefined) =>
  (n == null ? 'غير محدد' : Number(n).toLocaleString('ar-SA-u-nu-latn', { maximumFractionDigits: 1 }))
const rgb = (c: RGB) => `rgb(${c.join(',')})`
const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err))

export default function EnvelopePage() {
  const navigate = useNavigate()
  const [mode, setMode] = useState<'draw' | 'sample'>('draw') // draw: user's own parcel; sample: demo parcels
  const [form, setForm] = useState({ parcel_id: 'P-001', front_side: 'S' as Side })
  // the user's project; one state for the whole page so What-if can reuse it later
  const project = useProjectInput()
  const [points, setPoints] = useState<LngLat[]>([]) // vertices of the parcel being drawn (memory only)
  const [drawing, setDrawing] = useState(false)
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<District[] | null>(null)
  const map = useRef<MapHandle>(null)
  const [data, setData] = useState<EnvelopeResponse | null>(null)
  const [hidden, setHidden] = useState<Record<string, boolean>>({})
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [base, setBase] = useState<Basemap>('imagery')
  // guide zones for the map, and the spatial facts about the current parcel (memory only)
  const [zones, setZones] = useState<GeoJSON.FeatureCollection | null>(null)
  const [showZones, setShowZones] = useState(true)
  const [info, setInfo] = useState<ParcelInfo | null>(null)
  const [infoError, setInfoError] = useState<string | null>(null)
  const [infoLoading, setInfoLoading] = useState(false)
  const [sampleGeom, setSampleGeom] = useState<GeoJSON.Polygon | null>(null) // demo parcel outline, for the check
  const compliance = useCompliance()
  const [scenario, setScenario] = useState<GeoJSON.Feature | null>(null) // what-if block on the map
  const set = <K extends keyof typeof form>(k: K) => (v: (typeof form)[K]) => setForm({ ...form, [k]: v })

  const closed = !drawing && points.length >= 3
  const polygon = useMemo<GeoJSON.Polygon | null>(
    () => (closed ? { type: 'Polygon', coordinates: [[...points, points[0]]] } : null), [closed, points])

  // the city-wide zone is a synthetic rectangle: only the guide zones are drawn on the map
  useEffect(() => {
    getZones().then((fc) => setZones({ ...fc, features: fc.features.filter((f) => f.properties?.boundary !== 'city') }))
      .catch(() => setZones(null))
  }, [])

  const loadInfo = (poly: GeoJSON.Polygon) => {
    setInfoLoading(true); setInfoError(null)
    getParcelInfo(poly).then(setInfo).catch((err) => { setInfo(null); setInfoError(errorText(err)) })
      .finally(() => setInfoLoading(false))
  }
  const clearInfo = () => { setInfo(null); setInfoError(null); setSampleGeom(null); compliance.clear() }
  // a drawn parcel is analysed as soon as it is closed
  useEffect(() => { if (mode === 'draw' && polygon) loadInfo(polygon) }, [mode, polygon])

  const flyTo = (bbox: District['bbox']) => map.current?.fitBounds(bbox, 17)

  const search = async (e: FormEvent) => {
    e.preventDefault()
    if (!query.trim()) return
    try { setHits(await searchDistricts(query.trim())) } catch (err) { setError(errorText(err)) }
  }

  const startDrawing = () => {
    setPoints([]); setData(null); setError(null); clearInfo(); setDrawing(true)
    const m = map.current
    if (m && m.getZoom() < 16) m.zoomTo(17)
  }
  const finishDrawing = () => { if (points.length >= 3) setDrawing(false) }

  const onMapClick = (coordinate: LngLat) => {
    if (!drawing) return
    setPoints((p) => [...p, coordinate])
  }

  const requestBody = () => {
    // the building's floors decide the ministry guide's side/rear setback (2 m up to five floors, 3 m above)
    const num = (f: 'floors' | 'street_width_m') => (project.errors[f] ? null : toNumber(project.draft[f]))
    const courtyard = project.draft.has_courtyard === '' ? null : project.draft.has_courtyard === 'yes'
    const common = { project_type: project.draft.land_use, has_courtyard: courtyard, floors: num('floors') }
    if (mode === 'sample') return { ...common, parcel_id: form.parcel_id.trim() }
    return { ...common, parcel_geometry: polygon, front_side: form.front_side, street_width_m: num('street_width_m') }
  }

  // the compliance check request, rebuilt whenever an input changes (re-run in one click)
  const checkGeom = mode === 'draw' ? polygon : sampleGeom
  // a demo parcel carries its street width; what the user types in the project form wins (server side)
  const streetWidth = mode === 'sample' ? (data?.summary.street_width_m ?? null) : null
  const conditions = useMemo(() => ({ street_width_m: streetWidth }), [streetWidth])
  const checkRequest = useMemo<CheckRequest | null>(() => (checkGeom && project.value ? {
    parcel_geometry: checkGeom, project: project.value, conditions,
  } : null), [checkGeom, project.value, conditions])
  const sampleFront = data?.features.find(isParcel)?.properties.front_side ?? null
  const frontSide: Side | null = mode === 'draw' ? form.front_side : sampleFront
  const checkBlocked = !checkGeom
    ? (mode === 'draw' ? 'ارسم القطعة وأنهِ الرسم أولاً.' : 'احسب غلاف القطعة التجريبية أولاً.')
    : !project.value ? 'أكمل بيانات المشروع بقيم صحيحة أولاً.' : null

  const projectIsEmpty = (['building_height_m', 'floors', 'built_footprint_m2'] as const).every((k) => !project.draft[k])

  const run = async (e?: FormEvent) => {
    e?.preventDefault()
    if (mode === 'draw' && !polygon) { setError('ارسم حدود القطعة أولاً ثم اضغط «إنهاء الرسم».'); return }
    setError(null); setLoading(true)
    try {
      const body = requestBody()
      // demo parcel: start the project form from example values the user can change; the envelope already
      // uses the example's floors (the ministry side setback depends on them)
      const example = mode === 'sample' && form.parcel_id.trim() === 'P-002' && projectIsEmpty
      if (example) { project.fill(EXAMPLE_P002); body.floors = Number(EXAMPLE_P002.floors) }
      const res: EnvelopeResponse = await getEnvelope(body)
      setData(res); setHidden({})
      const parcelFeature = res.features.find(isParcel)
      if (parcelFeature) {
        map.current?.flyTo({ center: centroidOf(parcelFeature.geometry.coordinates[0]),
          zoom: 18.4, pitch: 55, bearing: 30, duration: 900 })
        if (mode === 'sample') { loadInfo(parcelFeature.geometry); setSampleGeom(parcelFeature.geometry) }
      }
    } catch (err) { setError(errorText(err)) } finally { setLoading(false) }
  }

  // «جرّب مثالًا جاهزًا»: fill parcel and project, then (once the state has settled) envelope, then check
  const [demo, setDemo] = useState<'idle' | 'envelope' | 'check'>('idle')
  const loadDemo = () => {
    setMode('sample'); setDrawing(false); setData(null); clearInfo(); setScenario(null)
    setForm((f) => ({ ...f, parcel_id: DEMO_PARCEL }))
    project.fill(DEMO_PROJECT)
    setDemo('envelope')
  }
  useEffect(() => {
    if (demo === 'envelope' && mode === 'sample' && form.parcel_id === DEMO_PARCEL) { setDemo('check'); run() }
  }, [demo, mode, form.parcel_id]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (demo === 'check' && checkRequest) { setDemo('idle'); compliance.run(checkRequest) }
  }, [demo, checkRequest]) // eslint-disable-line react-hooks/exhaustive-deps

  // the printable report: last check + inputs + a picture of the 3D view, kept in this tab's memory only
  const openReport = () => {
    if (!compliance.result || !project.value) return
    const label = mode === 'sample' ? `القطعة التجريبية ${form.parcel_id.trim()}`
      : `قطعة مرسومة${info?.district ? ` في حي ${info.district.name}` : ''}`
    const r: ReportData = { check: compliance.result, project: project.value, info, parcelLabel: label,
      mapImage: map.current?.snapshot() ?? null, createdAt: new Date().toISOString() }
    setReport(r) // also reachable at /report while this tab stays open
    setReportView(r)
  }
  // shown in place: the analysis page stays mounted underneath, so «رجوع» keeps parcel, inputs and results
  const [reportView, setReportView] = useState<ReportData | null>(null)

  const envelopes = useMemo(() => (data ? data.features.filter((f): f is GuideFeature => !isParcel(f)) : []), [data])
  const guideList = envelopes.filter((f) => f.properties.kind === 'guide')
  const colorOf = (f: GuideFeature): RGB => (f.properties.kind === 'combined'
    ? COMBINED_COLOR : GUIDE_COLORS[guideList.indexOf(f) % GUIDE_COLORS.length])
  const keyOf = (f: GuideFeature) => f.properties.guide_id ?? 'combined'

  const draft = useMemo<GeoJSON.Feature | null>(() => {
    if (mode !== 'draw' || !points.length || data) return null
    const ring = closed ? [...points, points[0]] : points
    return { type: 'Feature', properties: {}, geometry: closed
      ? { type: 'Polygon', coordinates: [ring] } : { type: 'LineString', coordinates: ring } }
  }, [mode, points, data, closed])
  const parcel = useMemo(() => (data ? data.features.filter(isParcel) : []), [data])
  const shownEnvelopes = useMemo(() => envelopes.filter((f) => !hidden[keyOf(f)])
    .map((f) => ({ ...f, properties: { ...f.properties, color: rgb(colorOf(f)) } as EnvelopeProps })),
  [envelopes, hidden])

  const isExample = (Object.entries(EXAMPLE_P002) as [keyof Draft, string][])
    .every(([k, v]) => project.draft[k] === v)

  const s = data?.summary
  const district = s?.parcel?.district?.name
  const approxZones = s?.parcel?.approximate_zones ?? []
  return (
    <main className="page full">
      {reportView && <ReportView data={reportView} onBack={() => setReportView(null)} />}
      <div className="workspace" style={reportView ? { display: 'none' } : undefined}>
        <aside className="panel">
          <button type="button" className="btn demo-btn block" onClick={loadDemo} disabled={loading || demo !== 'idle'}>
            {demo !== 'idle' ? 'جاري تحميل المثال...' : 'جرّب مثالًا جاهزًا'}</button>
          <div className="seg" role="tablist">
            <button type="button" className={mode === 'draw' ? 'on' : ''} onClick={() => { setMode('draw'); setData(null); clearInfo() }}>ارسم قطعتك</button>
            <button type="button" className={mode === 'sample' ? 'on' : ''} onClick={() => { setMode('sample'); setData(null); setDrawing(false); clearInfo() }}>قطع تجريبية</button>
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
                    <select value={form.front_side} onChange={(e) => set('front_side')(e.target.value as Side)}>
                      {SIDES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                    </select>
                  </Field>
                  <Field label="عرض الشارع (م)">
                    <input type="text" inputMode="decimal" dir="ltr" placeholder="مثال: 20" value={project.draft.street_width_m}
                      aria-invalid={!!project.errors.street_width_m}
                      onChange={(e) => project.set('street_width_m', e.target.value)} onBlur={() => project.touch('street_width_m')} />
                    {project.touched.street_width_m && project.errors.street_width_m &&
                      <div className="field-error" role="alert">{project.errors.street_width_m}</div>}
                  </Field>
                </div>
              </>
            ) : (
              <>
                <div className="card-title">القطعة التجريبية</div>
                <Field label="رقم القطعة (P-001 / P-002 / P-003)"><input value={form.parcel_id} onChange={(e) => set('parcel_id')(e.target.value)} /></Field>
              </>
            )}
            <Field label="نوع المشروع">
              <ProjectTypeSelect value={project.draft.land_use} onChange={(v: LandUse) => project.set('land_use', v)} />
            </Field>
            <button className="btn block" disabled={loading || drawing}>{loading ? 'جاري الحساب...' : 'احسب الغلاف'}</button>
            {error && <div className="alert bad">{error}</div>}
            {mode === 'draw' && <div className="muted">الرسم يبقى في متصفحك ويُرسل للتحليل فقط، ولا يُحفظ.</div>}
          </form>

          <ParcelInfoCard info={info} loading={infoLoading} error={infoError} />

          <ProjectForm state={project} parcelArea={info?.area_m2} exampleNote={isExample} />

          <ResultsPanel state={compliance} request={checkRequest} blockedReason={checkBlocked} />
          {compliance.result && project.value && (
            <button type="button" className="btn ghost block" onClick={openReport}>التقرير القابل للطباعة (PDF)</button>
          )}

          <WhatIfPanel base={project.value} geometry={checkGeom} frontSide={frontSide} conditions={conditions}
            parcelArea={info?.area_m2} onBuilding={setScenario}
            onAdopt={(v) => { project.fill(toDraft(v)); compliance.clear() }} />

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
              {approxZones.length > 0 && (
                <div className="alert warn-box">
                  تحذير: القطعة وقعت داخل نطاق {approxZones.join('، ')}. حدود هذا النطاق في العرض تقريبية وليست طبقة رسمية،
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
                        <div><span className="swatch" style={{ background: rgb(colorOf(f)) }} /><b>{p.guide_name}</b></div>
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
          <MapView ref={map} basemap={base} draft={draft} vertices={mode === 'draw' && !data ? points : NO_POINTS}
            parcel={parcel} envelopes={shownEnvelopes} drawing={drawing} onMapClick={onMapClick}
            tooltip={(p) => `${p.guide_name}\nالارتفاع: ${fmt(p.height_m)} م`}
            zones={zones} showZones={showZones} scenario={scenario} />
          {scenario && (
            <div className="overlay scenario-legend" role="note">
              <span className="zone-swatch scenario-swatch" aria-hidden="true" /> مبنى البديل من «ماذا لو؟»
              (ارتفاع {fmt(Number(scenario.properties?.height_m))} م)
            </div>
          )}
          {!data && mode === 'sample' && <div className="empty"><div><b>اختر قطعة تجريبية واحسب الغلاف</b></div></div>}
          {data && (
            <div className="overlay top">
              <b>كيف تقرأ العرض</b>
              <div className="muted">الأخضر: الغلاف المجمّع (استرشادي). أخفِه لتقارن أغلفة الأدلة.<br />الدليل الذي لا يحدد ارتفاعاً يظهر مسطحاً.</div>
            </div>
          )}
          <div className="overlay basemap-switch">
            {(Object.entries(BASEMAPS) as [Basemap, (typeof BASEMAPS)[Basemap]][]).map(([k, b]) => (
              <button key={k} type="button" className={k === base ? 'on' : ''} onClick={() => setBase(k)}>{b.label}</button>
            ))}
          </div>
          {zones && (
            <div className="overlay zones-legend">
              <label>
                <input type="checkbox" checked={showZones} onChange={(e) => setShowZones(e.target.checked)} />
                <span className="zone-swatch" aria-hidden="true" />نطاقات الأدلة
              </label>
              <span className="muted">حدود تقريبية — ليست بيانات رسمية</span>
            </div>
          )}
          <div className="overlay bottom">{BASEMAPS[base].credit}</div>
        </section>
      </div>
    </main>
  )
}
