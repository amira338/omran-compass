import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import type * as GeoJSON from 'geojson'
import MapView, { type Basemap, type EnvelopeProps, type LngLat, type MapHandle } from '../features/map/MapView'
import ProjectForm from '../features/project-form/ProjectForm'
import { toDraft, toNumber, useProjectInput, type BuildingType, type LandUse, type ProjectInput } from '../features/project-form/useProjectInput'
import { getParcelInfo, getProjectOptions, type ProjectOptions, getZones, type ParcelInfo, checkProject, type CheckResponse, type SiteConditions, analyzeParcel, type AnalyzeReport, getEnvelope, isParcel, type EnvelopeResponse, type GuideFeature, type Side, searchDistricts, healthOnce } from '../api'
import { setReport, type ReportData } from '../features/report/reportStore'
import { EXAMPLES, exampleById } from '../features/examples'
import AgentPanel, { type Phase } from '../features/agent/AgentPanel'
import ResultsTab, { type Contact } from '../features/agent/ResultsTab'
import KeyNumbers from '../features/agent/KeyNumbers'
import SpecialistDrawer from '../features/specialist/SpecialistDrawer'
import { fromConflict, fromRow, general, type ParcelFacts, type SpecialistDraft } from '../features/specialist/message'
import { analyses, type SavedAnalysis } from '../features/local/store'
import { dimensionsText, edgeText, edgesOf } from '../features/map/geom'
import { buildableFromLngLat } from '../features/project-form/buildable'
import type { AutoInfo } from '../features/project-form/ProjectForm'
import WhatIfTab from '../features/agent/WhatIfTab'
import EnvelopeTab from '../features/agent/EnvelopeTab'
import { conflictsOf, countsOf, fmt, rowsOf, specialZones, stepsOf, summaryOf, type AgentData } from '../features/agent/model'

type RGB = [number, number, number]
type Tab = 'results' | 'whatif' | 'envelope'
interface District { name: string; name_en?: string | null; bbox: [number, number, number, number] }

// brand-derived: clay, ochre, slate; the combined envelope is palm green
const GUIDE_COLORS: RGB[] = [[168, 100, 58], [201, 138, 46], [88, 98, 150], [150, 110, 160]]
const COMBINED_COLOR: RGB = [95, 181, 133]
const rgb = (c: RGB) => `rgb(${c.join(',')})`
const BASEMAPS: Record<Basemap, { label: string; credit: string }> = {
  imagery: { label: 'صورة جوية', credit: 'صور: Esri, Maxar, Earthstar Geographics · © OpenStreetMap contributors' },
  streets: { label: 'خريطة', credit: 'OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors' },
}
const SIDES: [Side, string][] = [['N', 'شمال'], ['E', 'شرق'], ['S', 'جنوب'], ['W', 'غرب']]
const LAND_USE: Record<LandUse, string> = { residential: 'سكني', commercial: 'تجاري', mixed: 'مختلط' }
const NODE_AR: Record<string, string> = {
  locate_parcel: 'تحديد موقع القطعة', applicable_requirements: 'الأدلة والاشتراطات السارية',
  compliance_check: 'الفحص بالقواعد الثابتة', source_quotes: 'نصوص المواد', explain: 'الشرح', assemble: 'تجميع التقرير',
}
const GEOPORTAL = 'https://mapservice.alriyadh.gov.sa/geoportal/geomap'
const NO_POINTS: LngLat[] = []
const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err))

function centroidOf(ring: number[][]): LngLat {
  const pts = ring.slice(0, -1)
  const [x, y] = pts.reduce(([a, b], [c, d]) => [a + c, b + d], [0, 0])
  return [x / pts.length, y / pts.length]
}

export default function AnalyzePage({ active = true }: { active?: boolean }) {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const project = useProjectInput()
  const map = useRef<MapHandle>(null)
  const [basemap, setBasemap] = useState<Basemap>('imagery')
  const [offline, setOffline] = useState(false)
  const [zones, setZones] = useState<GeoJSON.FeatureCollection | null>(null)
  const [showZones, setShowZones] = useState(true)

  // the parcel: a demo parcel or one drawn on the map (memory only, never stored)
  const [mode, setMode] = useState<'none' | 'sample' | 'draw'>('none')
  const [sampleId, setSampleId] = useState<string | null>(null)
  const [points, setPoints] = useState<LngLat[]>([])
  const [drawing, setDrawing] = useState(false)
  const [frontSide, setFrontSide] = useState<Side>('S')
  const [drawnArea, setDrawnArea] = useState<number | null>(null)
  const closed = mode === 'draw' && !drawing && points.length >= 3
  const polygon = useMemo<GeoJSON.Polygon | null>(
    () => (closed ? { type: 'Polygon', coordinates: [[...points, points[0]]] } : null), [closed, points])

  // the current run: each answer is kept as it comes back
  const [phase, setPhase] = useState<Phase>('idle')
  const [env, setEnv] = useState<EnvelopeResponse | null>(null)
  const [info, setInfo] = useState<ParcelInfo | null>(null)
  const [report, setAnalyzeReport] = useState<AnalyzeReport | null>(null)
  const [check, setCheck] = useState<CheckResponse | null>(null)
  const [checkSkipped, setCheckSkipped] = useState(false)
  const [geom, setGeom] = useState<GeoJSON.Polygon | null>(null)
  const [conditions, setConditions] = useState<SiteConditions>({})
  const [checkedProject, setCheckedProject] = useState<ProjectInput | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [revealed, setRevealed] = useState(0)
  const [t0, setT0] = useState(0)
  const [t1, setT1] = useState<number | null>(null)
  const [now, setNow] = useState(0)
  const runId = useRef(0)

  const [tab, setTab] = useState<Tab>('results')
  const [drawer, setDrawer] = useState(false)
  const [audit, setAudit] = useState(false)
  const [scenario, setScenario] = useState<GeoJSON.Feature | null>(null)
  const [hidden, setHidden] = useState<Record<string, boolean>>({})
  const [contact, setContact] = useState<SpecialistDraft | null>(null)
  const [savedId, setSavedId] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<District[] | null>(null)

  const [options, setOptions] = useState<ProjectOptions | null>(null)
  useEffect(() => {
    getProjectOptions().then(setOptions).catch(() => setOptions(null)) // the form works without them
    healthOnce().then((h) => setOffline(Boolean(h?.offline)))
    // the city-wide zone is a synthetic rectangle: only the guide zones are drawn on the map
    getZones().then((fc) => setZones({ ...fc, features: fc.features.filter((f) => f.properties?.boundary !== 'city') }))
      .catch(() => setZones(null))
  }, [])

  // the map's box changes size when the page is shown again or the results come in
  useEffect(() => { const t = setTimeout(() => map.current?.resize(), 60); return () => clearTimeout(t) }, [active, phase])

  const clearRun = () => {
    runId.current++
    setPhase('idle'); setEnv(null); setInfo(null); setAnalyzeReport(null); setCheck(null); setCheckSkipped(false)
    setGeom(null); setError(null); setRevealed(0); setT1(null); setScenario(null); setHidden({}); setCheckedProject(null)
    setSavedId(null)
  }
  const newParcel = () => {
    clearRun(); setMode('none'); setSampleId(null); setPoints([]); setDrawing(false); setDrawnArea(null); setTab('results')
    loadedExample.current = null
    if (params.get('example')) setParams({}, { replace: true })
  }

  const run = async () => {
    const id = ++runId.current
    const p = project.value
    const landUse = project.draft.land_use
    setPhase('running'); setError(null); setEnv(null); setInfo(null); setAnalyzeReport(null); setCheck(null)
    setCheckSkipped(!p); setCheckedProject(p); setRevealed(0); setT0(performance.now()); setNow(performance.now()); setT1(null)
    setScenario(null); setHidden({}); setDrawer(false); setSavedId(null)
    const street = p?.street_width_m ?? (mode === 'draw' ? toNumber(project.draft.street_width_m) : null)
    const common = { project_type: landUse, floors: p?.floors ?? null, has_courtyard: p?.has_courtyard ?? null,
      building_type: landUse === 'residential' ? project.draft.building_type || null : null,
      activity: landUse === 'residential' ? null : project.draft.activity || null, area_code: project.draft.area_code || null,
      activity_area_m2: p?.activity_area_m2 ?? null, units_count: p?.units_count ?? null, total_floor_area_m2: p?.total_floor_area_m2 ?? null }
    try {
      const e = await getEnvelope(mode === 'sample' ? { ...common, parcel_id: sampleId }
        : { ...common, parcel_geometry: polygon, front_side: frontSide, street_width_m: street })
      if (id !== runId.current) return
      setEnv(e)
      const pf = e.features.find(isParcel)
      const g = mode === 'sample' ? (pf?.geometry ?? null) : polygon
      if (!g) throw new Error('تعذر تحديد حدود القطعة.')
      if (pf) map.current?.flyTo({ center: centroidOf(pf.geometry.coordinates[0]), zoom: 18.2, pitch: 50, bearing: 25, duration: 900 })
      // a demo parcel carries its street width; what the user typed in the project form wins (server side)
      const cond: SiteConditions = { street_width_m: mode === 'sample' ? e.summary.street_width_m : null }
      setGeom(g); setConditions(cond)
      const mine = <T,>(f: (v: T) => void) => (v: T) => { if (id === runId.current) f(v) }
      const results = await Promise.allSettled([
        getParcelInfo(g).then(mine(setInfo)),
        analyzeParcel({ ...(mode === 'sample' ? { parcel_id: sampleId! } : { parcel_geometry: g, front_side: frontSide }),
          ...common, street_width_m: street, unit_area_m2: p?.avg_unit_area_m2 ?? null }).then(mine(setAnalyzeReport)),
        p ? checkProject({ parcel_geometry: g, project: p, conditions: cond }).then(mine(setCheck)) : Promise.resolve(),
      ])
      if (id !== runId.current) return
      const failed = results.find((r): r is PromiseRejectedResult => r.status === 'rejected')
      if (failed) setError(errorText(failed.reason))
    } catch (err) {
      if (id === runId.current) setError(errorText(err))
    } finally {
      if (id === runId.current) setT1(performance.now())
    }
  }

  // a ready example from the landing page (?example=...): fill parcel and project, then run once the state settled
  const loadedExample = useRef<string | null>(null)
  const [pending, setPending] = useState(false)
  const [rerun, setRerun] = useState(false) // «اعتمد البديل»: run again once the form holds the adopted values
  useEffect(() => { if (rerun && project.value) { setRerun(false); run() } }, [rerun, project.value]) // eslint-disable-line react-hooks/exhaustive-deps
  const exampleId = params.get('example')
  useEffect(() => {
    const ex = exampleById(exampleId)
    if (!ex) { loadedExample.current = null; return }
    if (loadedExample.current === ex.id) return
    loadedExample.current = ex.id
    clearRun(); setMode('sample'); setSampleId(ex.parcelId); setPoints([]); setDrawing(false)
    project.fill(ex.project); setTab(ex.tab); setPending(true)
  }, [exampleId]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (pending && mode === 'sample' && sampleId && project.value) { setPending(false); run() }
  }, [pending, mode, sampleId, project.value]) // eslint-disable-line react-hooks/exhaustive-deps

  // a parcel drawn on «استكشف الخريطة», or a saved analysis from «تحليلاتي» (router state, memory only)
  const location = useLocation()
  useEffect(() => {
    const st = location.state as { points?: LngLat[]; saved?: SavedAnalysis } | null
    if (!st || (!st.points && !st.saved)) return
    navigate('/analyze', { replace: true, state: null })
    loadedExample.current = null
    clearRun(); setTab('results')
    const s = st.saved
    if (s?.project) project.fill(s.project)
    if (s?.sampleId) { setMode('sample'); setSampleId(s.sampleId); setPoints([]); setDrawing(false); setPending(true); return }
    const pts = st.points ?? s?.points ?? null
    if (!pts || pts.length < 3) return
    setMode('draw'); setSampleId(null); setPoints(pts); setDrawing(false)
    if (s?.frontSide) setFrontSide(s.frontSide as Side)
    const poly: GeoJSON.Polygon = { type: 'Polygon', coordinates: [[...pts, pts[0]]] }
    getParcelInfo(poly).then((i) => setDrawnArea(i.area_m2)).catch(() => setDrawnArea(null))
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1])
    setTimeout(() => map.current?.fitBounds([Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)], 19), 300)
    if (s?.project) setPendingDraw(true); else setDrawer(true)
  }, [location.state]) // eslint-disable-line react-hooks/exhaustive-deps
  const [pendingDraw, setPendingDraw] = useState(false)
  useEffect(() => {
    if (pendingDraw && mode === 'draw' && polygon) { setPendingDraw(false); run() }
  }, [pendingDraw, mode, polygon]) // eslint-disable-line react-hooks/exhaustive-deps

  // live seconds while the agent works
  useEffect(() => {
    if (phase !== 'running' || t1 != null) return
    const t = setInterval(() => setNow(performance.now()), 100)
    return () => clearInterval(t)
  }, [phase, t1])

  const conflicts = useMemo(() => conflictsOf(report, check), [report, check])
  const rows = useMemo(() => rowsOf(check, conflicts), [check, conflicts])
  const data: AgentData = { info, report, check, checkSkipped, conflicts, rows }
  const steps = stepsOf(data)
  const summary = summaryOf(steps, data)
  let readyCount = 0
  for (const s of steps) { if (!s.ready) break; readyCount++ }

  // reveal the steps one by one, each only once its real answer is in
  useEffect(() => {
    if (phase !== 'running') return
    if (revealed < readyCount) {
      const t = setTimeout(() => setRevealed((r) => r + 1), revealed === 0 ? 350 : 550)
      return () => clearTimeout(t)
    }
    if (t1 == null) return
    if (revealed >= steps.length) setPhase('done')
    else if (error) setPhase('error')
  }, [phase, revealed, readyCount, t1, error, steps.length])

  const district = info?.district?.name ?? report?.parcel?.district?.name ?? null
  const area = info?.area_m2 ?? env?.summary.area_m2 ?? drawnArea
  const parcelLabel = mode === 'sample' ? `القطعة التجريبية ${sampleId}${district ? ` · حي ${district}` : ''}`
    : `قطعة مرسومة${district ? ` في حي ${district}` : ''}`

  const buildReport = useCallback((withImage: boolean): ReportData | null => {
    if (!check || !checkedProject) return null
    return { check, project: checkedProject, info, parcelLabel, mapImage: withImage ? (map.current?.snapshot() ?? null) : null,
      createdAt: new Date().toISOString(), conflicts, auditTrail: report?.audit_trail ?? [] }
  }, [check, checkedProject, info, parcelLabel, conflicts, report])
  // keep the sidebar's «التقرير» on the latest result (memory only)
  useEffect(() => {
    if (phase !== 'done') return
    const t = setTimeout(() => { const r = buildReport(true); if (r) setReport(r) }, 1200)
    return () => clearTimeout(t)
  }, [phase, buildReport])
  const facts: ParcelFacts = { label: parcelLabel, area_m2: area ?? null,
    zones: specialZones(info).map((z) => z.name), landUse: LAND_USE[project.draft.land_use] }
  const contactAbout = (about: Contact) => setContact(about === 'general'
    ? general(rows, conflicts, (report?.guides ?? []).map((g) => g.short_name ?? `${g.name} (${g.version})`), facts)
    : 'conflict' in about ? fromConflict(about.conflict, facts) : fromRow(about.row, facts))
  const save = () => {
    const a = analyses.add({ parcelLabel, district, area_m2: area ?? null, landUse: project.draft.land_use,
      sampleId: mode === 'sample' ? sampleId : null, points: mode === 'draw' ? points : null,
      frontSide: mode === 'draw' ? frontSide : null, project: project.draft,
      counts: check ? countsOf(rows) : null, guides: (report?.guides ?? []).map((g) => g.short_name ?? `${g.name} (${g.version})`) })
    setSavedId(a.id)
  }
  const openReport = () => { const r = buildReport(true); if (r) { setReport(r); navigate('/report') } }

  // map data
  const envelopes = useMemo(() => (env ? env.features.filter((f): f is GuideFeature => !isParcel(f)) : []), [env])
  const guideList = envelopes.filter((f) => f.properties.kind === 'guide')
  const colorOf = (f: GuideFeature) => rgb(f.properties.kind === 'combined'
    ? COMBINED_COLOR : GUIDE_COLORS[guideList.indexOf(f) % GUIDE_COLORS.length])
  const keyOf = (f: GuideFeature) => f.properties.guide_id ?? 'combined'
  const shownEnvelopes = useMemo(() => envelopes.filter((f) => !hidden[keyOf(f)])
    .map((f) => ({ ...f, properties: { ...f.properties, color: colorOf(f) } as EnvelopeProps })),
  [envelopes, hidden]) // eslint-disable-line react-hooks/exhaustive-deps
  const parcelFeatures = useMemo(() => (env ? env.features.filter(isParcel) : []), [env])
  const draft = useMemo<GeoJSON.Feature | null>(() => {
    if (mode !== 'draw' || !points.length || env) return null
    const ring = closed ? [...points, points[0]] : points
    return { type: 'Feature', properties: {}, geometry: closed
      ? { type: 'Polygon', coordinates: [ring] } : { type: 'LineString', coordinates: ring } }
  }, [mode, points, env, closed])

  const startDrawing = () => {
    clearRun(); setMode('draw'); setSampleId(null); setPoints([]); setDrawnArea(null); setDrawing(true)
    if (params.get('example')) setParams({}, { replace: true })
    const m = map.current
    if (m && m.getZoom() < 16) m.zoomTo(17)
  }
  const finishDrawing = () => {
    if (points.length < 3) return
    setDrawing(false)
    const poly: GeoJSON.Polygon = { type: 'Polygon', coordinates: [[...points, points[0]]] }
    getParcelInfo(poly).then((i) => setDrawnArea(i.area_m2)).catch(() => setDrawnArea(null))
    setDrawer(true) // the project comes next
  }

  const search = async (e: FormEvent) => {
    e.preventDefault()
    if (!query.trim()) return
    try { setHits(await searchDistricts(query.trim())) } catch (err) { setError(errorText(err)) }
  }

  // the parcel's corners: the server's parcel once analysed, else the drawn corners
  const ring = useMemo<LngLat[]>(() => {
    const pf = parcelFeatures[0]
    if (pf) return pf.geometry.coordinates[0] as LngLat[]
    return mode === 'draw' ? points : []
  }, [parcelFeatures, mode, points])
  const edgeLabels = useMemo(() => edgesOf(ring).filter((e) => e.length >= 0.5).map((e) => ({ at: e.at, text: edgeText(e.length) })), [ring])
  const dims = ring.length >= 3 && !drawing ? dimensionsText(ring, area ?? null) : null

  // the two areas of the project form, estimated from the parcel and the user's setbacks (buildable.ts)
  const frontDir: Side | null = mode === 'draw' ? frontSide : (parcelFeatures[0]?.properties.front_side ?? null)
  const sbText = [project.draft.setback_front, project.draft.setback_side, project.draft.setback_rear]
  const sbNum = sbText.map(toNumber)
  const sbOk = sbNum.every((x) => x != null && Number.isFinite(x) && x >= 0)
  const hasParcel = mode === 'sample' ? !!parcelFeatures[0] : closed
  const est = useMemo(() => (hasParcel && frontDir && sbOk
    ? buildableFromLngLat(ring, frontDir, { front: sbNum[0]!, side: sbNum[1]!, rear: sbNum[2]! }) : null),
  [hasParcel, frontDir, sbOk, ring, ...sbText]) // eslint-disable-line react-hooks/exhaustive-deps
  const autoFootprint = est && est.area > 0 ? String(Math.floor(est.area + 1e-6)) : ''
  useEffect(() => { if (!project.manual.built_footprint_m2) project.setAuto('built_footprint_m2', autoFootprint) },
    [autoFootprint, project.manual.built_footprint_m2]) // eslint-disable-line react-hooks/exhaustive-deps
  const fpNow = toNumber(project.draft.built_footprint_m2), floorsNow = toNumber(project.draft.floors)
  const autoTotal = fpNow && floorsNow && Number.isFinite(fpNow) && Number.isInteger(floorsNow) && floorsNow > 0
    ? String(Math.round(fpNow * floorsNow * 100) / 100) : ''
  useEffect(() => { if (!project.manual.total_floor_area_m2) project.setAuto('total_floor_area_m2', autoTotal) },
    [autoTotal, project.manual.total_floor_area_m2]) // eslint-disable-line react-hooks/exhaustive-deps
  const guideFootprint = envelopes.find((e) => e.properties.kind === 'combined')?.properties.footprint_area_m2 ?? null
  const auto: AutoInfo = {
    status: !hasParcel ? 'needParcel' : !frontDir ? 'needSide' : !sbOk ? 'needSetbacks' : est && est.area > 0 ? 'ok' : 'zero',
    approximate: !!est?.approximate, guideFootprint,
  }

  const parcelReady = mode === 'sample' ? !!sampleId : !!polygon
  const v = project.value
  const showResults = phase !== 'idle' && (phase === 'done' || revealed > 0)
  const seconds = ((t1 ?? now) - t0) / 1000

  return (
    <div className="o-page o-analyze">
      <header className="o-top">
        <h1 className="o-crumb">حلّل أرضك</h1>
        {phase === 'idle' ? (
          <>
            <form className="o-search" role="search" onSubmit={search}>
              <span aria-hidden="true">⌕</span>
              <input placeholder="ابحث عن حي، أو ارسم حدود أرضك على الخريطة" value={query} aria-label="اسم الحي"
                onChange={(e) => { setQuery(e.target.value); setHits(null) }} />
              {hits && (
                <div className="o-hits">
                  {hits.length === 0 ? <div className="o-muted">لا يوجد حي بهذا الاسم في بيانات OpenStreetMap.</div>
                    : hits.map((h) => (
                      <button key={h.name + h.bbox[0]} type="button"
                        onClick={() => { map.current?.fitBounds(h.bbox, 17); setHits(null); setQuery(h.name) }}>
                        {h.name}{h.name_en && <span className="o-muted"> · {h.name_en}</span>}</button>))}
                </div>
              )}
            </form>
            <button type="button" className="o-btn ghost" onClick={startDrawing} disabled={drawing}>✎ ارسم القطعة</button>
          </>
        ) : (
          <>
            <span className="o-muted">{[district && `حي ${district}`, dims ?? (area != null && `${fmt(area, 0)} م²`), LAND_USE[project.draft.land_use]].filter(Boolean).join(' · ')}</span>
            {phase === 'done' && (
              <button type="button" className="o-btn ghost o-push" onClick={save} disabled={!!savedId}>
                {savedId ? '★ حُفظ في تحليلاتي' : '☆ احفظ في تحليلاتي'}</button>
            )}
            <button type="button" className={`o-btn ghost ${phase === 'done' ? '' : 'o-push'}`} onClick={newParcel}>قطعة جديدة</button>
          </>
        )}
      </header>

      <div className="o-work">
        <div className="o-agent">
          <AgentPanel phase={phase} steps={steps} summary={summary} revealed={revealed} seconds={seconds} error={error}
            canReport={!!check} onReport={openReport} onAudit={() => setAudit(true)}
            idle={<IdleIntro drawing={drawing} mode={mode} parcelReady={parcelReady} onDraw={startDrawing}
              onRun={() => (v ? run() : setDrawer(true))} />} />

          <section className="o-card o-proj" aria-labelledby="proj-title">
            <div className="o-proj-hd">
              <b id="proj-title">مشروعك</b>
              <button type="button" className="o-linkbtn" onClick={() => setDrawer(true)}>تعديل</button>
            </div>
            {v ? (
              <div className="o-kvs">
                <span className="o-kv">{v.building_type ? (v.building_type === 'villa' ? 'فيلا' : 'عمارة سكنية')
                  : options?.activities.find((a) => a.key === v.activity)?.label ?? LAND_USE[v.land_use]}</span>
                <span className="o-kv">أدوار <b>{fmt(v.floors)}</b></span>
                <span className="o-kv">ارتفاع <b>{fmt(v.building_height_m)} م</b></span>
                <span className="o-kv">ارتداد أمامي <b>{fmt(v.setbacks_m.front)} م</b></span>
                <span className="o-kv">مواقف <b>{fmt(v.parking_spaces)}</b></span>
                <span className="o-kv">وحدات <b>{fmt(v.units_count)}</b></span>
              </div>
            ) : <div className="o-muted o-small">لم تُدخل بيانات مشروعك بعد. أدخلها ليقارنها الوكيل بالاشتراطات.</div>}
            {phase === 'done' && checkedProject && v && JSON.stringify(v) !== JSON.stringify(checkedProject) && (
              <div className="o-note info o-small">تغيّرت بيانات المشروع بعد آخر تحليل. <button type="button" className="o-linkbtn" onClick={run}>أعد التحليل</button></div>
            )}
          </section>
          <div className="o-gov"><span aria-hidden="true">ⓘ</span><span>التقرير استرشادي. الوكيل لا يحسم التعارض بين الأدلة، بل يحيله للجهة المختصة مع المصدر. لا تُحفظ أي بيانات.</span></div>
        </div>

        <div className="o-res">
          <div className={`o-mapwrap ${showResults ? 'sm' : ''} ${drawing ? 'drawing' : ''}`}>
            <MapView ref={map} basemap={basemap} draft={draft} vertices={mode === 'draw' && !env ? points : NO_POINTS}
              parcel={parcelFeatures} envelopes={shownEnvelopes} drawing={drawing}
              onMapClick={(c) => { if (drawing) setPoints((p) => [...p, c]) }}
              tooltip={(p) => `${p.guide_name}\nالارتفاع: ${p.height_m == null ? 'غير محدد' : `${fmt(p.height_m, 1)} م`}`}
              zones={zones} showZones={showZones} scenario={scenario} labels={edgeLabels} />
            <div className="o-maptools">
              <button type="button" aria-label="تكبير" onClick={() => map.current?.zoomBy(1)}>＋</button>
              <button type="button" aria-label="تصغير" onClick={() => map.current?.zoomBy(-1)}>－</button>
              {parcelFeatures[0] && <button type="button" aria-label="اذهب إلى القطعة" onClick={() => map.current?.flyTo({
                center: centroidOf(parcelFeatures[0].geometry.coordinates[0]), zoom: 18.2, pitch: 50, bearing: 25 })}>⛶</button>}
              <button type="button" className="o-3d" aria-label="عرض ثلاثي الأبعاد"
                onClick={() => map.current?.setPitch((map.current?.getPitch() ?? 0) > 10 ? 0 : 55)}>3D</button>
            </div>
            {drawing && (
              <div className="o-drawbar" role="status">
                <span>اضغط على أركان القطعة على الخريطة واحدًا تلو الآخر ({fmt(points.length)} نقاط)</span>
                <button type="button" className="o-btn sm" disabled={points.length < 3} onClick={finishDrawing}>إنهاء الرسم</button>
                <button type="button" className="o-btn ghost sm" disabled={!points.length} onClick={() => setPoints(points.slice(0, -1))}>تراجع</button>
                <button type="button" className="o-btn ghost sm" onClick={newParcel}>إلغاء</button>
              </div>
            )}
            <div className="o-legend">
              <div><span className="o-lg-parcel" aria-hidden="true" />قطعتك</div>
              {zones && (
                <label><input type="checkbox" checked={showZones} onChange={(e) => setShowZones(e.target.checked)} />
                  <span className="o-lg-zone" aria-hidden="true" />نطاق دليل خاص <span className="o-muted">(حدود تقريبية)</span></label>
              )}
              {scenario && <div><span className="o-lg-scn" aria-hidden="true" />مبنى البديل من «ماذا لو؟»</div>}
            </div>
            {!offline && (
              <div className="o-basemap">
                {(Object.keys(BASEMAPS) as Basemap[]).map((k) => (
                  <button key={k} type="button" className={k === basemap ? 'on' : ''} onClick={() => setBasemap(k)}>{BASEMAPS[k].label}</button>
                ))}
                <span className="o-credit">{BASEMAPS[basemap].credit}</span>
              </div>
            )}
          </div>

          {showResults && (
            <section className="o-card o-tabs-card">
              <div className="o-tabs" role="tablist">
                {([['results', 'النتائج'], ['whatif', 'ماذا لو؟'], ['envelope', 'الغلاف ثلاثي الأبعاد']] as [Tab, string][]).map(([k, l]) => (
                  <button key={k} type="button" role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>
                ))}
              </div>
              <div className="o-panel">
                {tab === 'results' && (phase === 'done' || phase === 'error'
                  ? <ResultsTab check={check} report={report} rows={rows} conflicts={conflicts}
                      onEditProject={() => setDrawer(true)} onContact={contactAbout}
                      keyNumbers={<KeyNumbers check={check} report={report} envelopes={envelopes} project={checkedProject} conflicts={conflicts} />} />
                  : <div className="o-muted">النتائج تظهر هنا حين ينتهي الوكيل…</div>)}
                {tab === 'whatif' && (checkedProject && geom && check
                  ? <WhatIfTab base={checkedProject} geometry={geom} frontSide={mode === 'draw' ? frontSide : (parcelFeatures[0]?.properties.front_side ?? null)}
                      conditions={conditions} parcelArea={area} onBuilding={setScenario}
                      onAdopt={(p) => { project.fill(toDraft(p)); setTab('results'); setRerun(true) }} />
                  : <div className="o-muted">{phase === 'running' ? 'يتاح بعد انتهاء التحليل…' : 'أدخل بيانات مشروعك أولًا لتجرّب بدائل له.'}</div>)}
                {tab === 'envelope' && (
                  <EnvelopeTab envelopes={envelopes} colorOf={colorOf} hidden={hidden} keyOf={keyOf}
                    onToggle={(k) => setHidden((h) => ({ ...h, [k]: !h[k] }))} onTilt={() => map.current?.setPitch(60)} />
                )}
              </div>
            </section>
          )}
        </div>
      </div>

      {drawer && (
        <div className="o-drawer-bg" onClick={(e) => { if (e.target === e.currentTarget) setDrawer(false) }}>
          <aside className="o-drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
            <header className="o-drawer-hd">
              <b id="drawer-title">بيانات مشروعك</b>
              <span className="o-drawer-tools">
                <Link className="o-linkbtn o-small" to="/help#project-data" onClick={() => setDrawer(false)}>؟ كيف أعبّيها</Link>
                <button type="button" className="o-x" aria-label="إغلاق" onClick={() => setDrawer(false)}>✕</button>
              </span>
            </header>
            <div className="o-drawer-body">
              <div className="grid-2">
                <label className="field">نوع المشروع
                  <select value={project.draft.land_use} onChange={(e) => project.set('land_use', e.target.value as LandUse)}>
                    {(Object.keys(LAND_USE) as LandUse[]).map((k) => <option key={k} value={k}>{LAND_USE[k]}</option>)}
                  </select>
                </label>
                {mode === 'draw' && (
                  <label className="field">واجهة القطعة على الشارع
                    <select value={frontSide} onChange={(e) => setFrontSide(e.target.value as Side)}>
                      {SIDES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                    </select>
                  </label>
                )}
              </div>
              <div className="grid-2">
                {project.draft.land_use === 'residential' ? (
                  <label className="field">نوع المبنى
                    <select value={project.draft.building_type} onChange={(e) => project.set('building_type', e.target.value as BuildingType)}>
                      <option value="">غير محدد</option><option value="villa">فيلا</option><option value="apartment">عمارة سكنية</option>
                    </select>
                  </label>
                ) : (options?.activities.length ?? 0) > 0 && (
                  <label className="field">نوع النشاط
                    <select value={project.draft.activity} onChange={(e) => project.set('activity', e.target.value)}>
                      <option value="">غير محدد</option>
                      {[...new Set(options!.activities.map((a) => a.group))].map((g) => (
                        <optgroup key={g} label={g}>
                          {options!.activities.filter((a) => a.group === g).map((a) => <option key={a.key} value={a.key}>{a.label}</option>)}
                        </optgroup>
                      ))}
                    </select>
                  </label>
                )}
                {(options?.areas.length ?? 0) > 0 && (
                  <label className="field">أرضك في منطقة لها كود خاص؟
                    <select value={project.draft.area_code} onChange={(e) => project.set('area_code', e.target.value)}>
                      <option value="">لا، أو لا أعرف</option>
                      {[...new Set(options!.areas.map((a) => a.group))].map((g) => (
                        <optgroup key={g} label={g}>
                          {options!.areas.filter((a) => a.group === g).map((a) => <option key={a.zone_id} value={a.zone_id}>{a.name}</option>)}
                        </optgroup>
                      ))}
                    </select>
                  </label>
                )}
              </div>
              {mode === 'draw' && (
                <label className="field">عرض الشارع (م)
                  <input type="text" inputMode="decimal" dir="ltr" placeholder="مثال: 20" value={project.draft.street_width_m}
                    onChange={(e) => project.set('street_width_m', e.target.value)} onBlur={() => project.touch('street_width_m')} />
                </label>
              )}
              <ProjectForm state={project} parcelArea={area} auto={auto} />
              {mode === 'draw' && <a className="o-muted link o-small" href={GEOPORTAL} target="_blank" rel="noreferrer">تعرف رقم المخطط والقطعة؟ ابحث عنها في بوابة أمانة الرياض الرسمية ↗</a>}
            </div>
            <footer className="o-drawer-ft">
              <button type="button" className="o-btn o-grow" disabled={!parcelReady || drawing} onClick={run}>
                {phase === 'idle' ? 'ابدأ التحليل' : 'أعد التحليل'}</button>
              <button type="button" className="o-btn ghost" onClick={() => setDrawer(false)}>إغلاق</button>
            </footer>
            {!parcelReady && <div className="o-muted o-small o-drawer-note">حدّد قطعتك أولًا: ارسمها على الخريطة أو اختر مثالًا جاهزًا.</div>}
            {parcelReady && !v && <div className="o-muted o-small o-drawer-note">يمكنك التحليل بدون بيانات المشروع: يعرض الوكيل الأدلة والتعارضات فقط.</div>}
          </aside>
        </div>
      )}

      {contact && <SpecialistDrawer draft={contact} onClose={() => setContact(null)} />}

      {audit && (
        <div className="o-drawer-bg" onClick={(e) => { if (e.target === e.currentTarget) setAudit(false) }}>
          <aside className="o-drawer" role="dialog" aria-modal="true" aria-labelledby="audit-title">
            <header className="o-drawer-hd">
              <b id="audit-title">سجل التدقيق</b>
              <button type="button" className="o-x" aria-label="إغلاق" onClick={() => setAudit(false)}>✕</button>
            </header>
            <div className="o-drawer-body">
              <h3 className="o-h3">خطوات الوكيل (الأدلة والتعارضات)</h3>
              <ol className="o-audit">{(report?.audit_trail ?? []).map((a, i) => <li key={i}>{a}</li>)}</ol>
              {check?.trail && <>
                <h3 className="o-h3">فحص مشروعك بالقواعد الثابتة</h3>
                <ol className="o-audit">{check.trail.map((t, i) => <li key={i}><b>{NODE_AR[t.node] ?? t.node}:</b> {t.detail}</li>)}</ol>
              </>}
              {check?.data_versions && <p className="o-muted o-small">نسخ جداول القواعد: {check.data_versions.map((d) => `${d.file} (${d.sha256.slice(0, 12)})`).join('، ')}</p>}
            </div>
          </aside>
        </div>
      )}
    </div>
  )
}

function IdleIntro({ drawing, mode, parcelReady, onDraw, onRun }:
  { drawing: boolean; mode: string; parcelReady: boolean; onDraw: () => void; onRun: () => void }) {
  if (drawing) return <p className="o-idle">ارسم حدود أرضك على الخريطة: اضغط على كل ركن، ثم «إنهاء الرسم».</p>
  if (mode === 'draw' && parcelReady) return (
    <div className="o-idle">
      <p>رسمت قطعتك. أدخل بيانات مشروعك ثم ابدأ التحليل.</p>
      <button type="button" className="o-btn" onClick={onRun}>ابدأ التحليل</button>
    </div>
  )
  return (
    <div className="o-idle">
      <p>حدّد أرضك وأنا أقرأ لك الأدلة السارية عليها خطوة بخطوة، وأوثّق كل اشتراط بمصدره، وأحيل أي تعارض للجهة المختصة.</p>
      <button type="button" className="o-btn" onClick={onDraw}>✎ ارسم قطعتك على الخريطة</button>
      <div className="o-muted o-small o-idle-or">أو جرّب مثالًا جاهزًا:</div>
      <div className="o-idle-ex">
        {EXAMPLES.map((e) => <Link key={e.id} to={`/analyze?example=${e.id}`} className="o-kv as-link">{e.title}</Link>)}
      </div>
    </div>
  )
}
