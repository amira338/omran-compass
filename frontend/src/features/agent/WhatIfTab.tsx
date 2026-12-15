import { useEffect, useMemo, useState } from 'react'
import type * as GeoJSON from 'geojson'
import type { CheckResult, CheckStatus, SiteConditions } from '../../api/check'
import type { Side, WhatIfRequest } from '../../api/whatif'
import type { ProjectInput } from '../project-form/useProjectInput'
import { useWhatIf } from '../whatif/useWhatIf'
import { Chip } from './ResultsTab'
import { fmt, requiredText, shortArticle, withUnit, type UiStatus } from './model'

type Key = 'floors' | 'building_height_m' | 'parking_spaces' | 'front' | 'side' | 'rear' | 'built_footprint_m2'
interface Control { key: Key; label: string; unit: string; min: number; max: number; step: number; metric: string }

const read = (p: ProjectInput, k: Key): number => (k === 'front' || k === 'side' || k === 'rear' ? p.setbacks_m[k] : p[k])

/** Change one value of the scenario. The total floor area follows footprint × floors when it did in the original. */
function write(p: ProjectInput, k: Key, v: number, derivedTotal: boolean): ProjectInput {
  const next: ProjectInput = k === 'front' || k === 'side' || k === 'rear'
    ? { ...p, setbacks_m: { ...p.setbacks_m, [k]: v } } : { ...p, [k]: v }
  next.total_floor_area_m2 = derivedTotal ? next.built_footprint_m2 * next.floors
    : Math.max(next.total_floor_area_m2, next.built_footprint_m2)
  return next
}

// the check's own words for a status, but in the vocabulary of the new screens
const uiOf = (s: CheckStatus | null): UiStatus | null => (s === 'compliant' ? 'ok' : s === 'conflict' ? 'bad' : s === 'uncertain' ? 'warn' : null)

interface Props {
  base: ProjectInput
  geometry: GeoJSON.Polygon
  frontSide: Side | null
  conditions: SiteConditions
  parcelArea: number | null | undefined
  onAdopt: (p: ProjectInput) => void
  onBuilding: (f: GeoJSON.Feature | null) => void
}

/** «ماذا لو؟»: move a value and see its effect at once (POST /api/whatif, rule-based, nothing stored). */
export default function WhatIfTab({ base, geometry, frontSide, conditions, parcelArea, onAdopt, onBuilding }: Props) {
  const [variant, setVariant] = useState<ProjectInput>(base)
  useEffect(() => setVariant(base), [base])
  const derivedTotal = base.total_floor_area_m2 === base.built_footprint_m2 * base.floors

  const request = useMemo<WhatIfRequest>(() => ({ parcel_geometry: geometry, base, variant, conditions, front_side: frontSide }),
    [geometry, base, variant, conditions, frontSide])
  const { result, error, loading } = useWhatIf(request)
  useEffect(() => { onBuilding(result?.variant_building ?? null) }, [result, onBuilding])
  useEffect(() => () => onBuilding(null), [onBuilding])

  const controls: Control[] = useMemo(() => {
    const area = Math.max(parcelArea ?? 0, base.built_footprint_m2, 100)
    return [
      { key: 'floors', label: 'عدد الأدوار', unit: 'دور', min: 1, max: Math.max(12, base.floors * 2), step: 1, metric: 'floors' },
      { key: 'parking_spaces', label: 'عدد المواقف', unit: 'موقف', min: 0, max: Math.max(40, base.parking_spaces * 2), step: 1, metric: 'parking_per_unit' },
      { key: 'front', label: 'الارتداد الأمامي', unit: 'م', min: 0, max: 20, step: 0.5, metric: 'setback_front_m' },
      { key: 'side', label: 'الارتداد الجانبي', unit: 'م', min: 0, max: 20, step: 0.5, metric: 'setback_side_m' },
      { key: 'rear', label: 'الارتداد الخلفي', unit: 'م', min: 0, max: 20, step: 0.5, metric: 'setback_rear_m' },
      { key: 'building_height_m', label: 'ارتفاع المبنى', unit: 'م', min: 3, max: Math.max(60, base.building_height_m * 2), step: 0.5, metric: 'height_m' },
      { key: 'built_footprint_m2', label: 'مساحة الدور الأرضي', unit: 'م²', min: 10, max: Math.round(area), step: 10, metric: 'coverage_ratio' },
    ]
  }, [base, parcelArea])

  const after = new Map<string, CheckResult>((result?.variant.results ?? []).map((r) => [r.metric, r]))
  const changes = (result?.diff ?? []).filter((d) => d.change !== 'same' || d.status_before !== d.status_after)
  const same = JSON.stringify(base) === JSON.stringify(variant)
  const fits = result?.variant_building?.properties.fits

  return (
    <div className="o-wi">
      <p className="o-muted o-mb">حرّك القيم وشوف أثرها فورًا على الاشتراطات والغلاف. لا شيء يُحفظ.</p>
      <div className="o-wg">
        <div>
          {controls.map((c) => {
            const v = read(variant, c.key), was = read(base, c.key)
            const r = after.get(c.metric)
            const st = uiOf(r?.status ?? null)
            const src = r && (r.sources.find((s) => s.value === r.limit) ?? r.sources[0])
            const pct = ((v - c.min) / (c.max - c.min || 1)) * 100
            const id = `wi-${c.key}`
            return (
              <div key={c.key} className="o-sl">
                <div className="o-sl-hd">
                  <label htmlFor={id}><b>{c.label}</b></label>
                  <span className="o-num">{v !== was && <><span className="o-muted o-strike">{fmt(was)}</span> <span className="o-muted">←</span> </>}
                    <b className="o-pri">{withUnit(v, c.unit === 'دور' || c.unit === 'موقف' ? '' : c.unit)}</b></span>
                </div>
                <input id={id} type="range" className="o-range" min={c.min} max={c.max} step={c.step} value={v}
                  style={{ ['--p' as string]: `${pct}%` }} aria-valuetext={`${fmt(v)} ${c.unit}`}
                  onChange={(e) => setVariant(write(variant, c.key, Number(e.target.value), derivedTotal))} />
                <div className="o-sl-ft">
                  <span className="o-muted o-small">{r
                    ? `${r.operator === '<=' ? 'الحد الأقصى' : 'المطلوب'} ${requiredText(r.operator, r.limit, r.unit)}${src ? ` · ${shortArticle(src.article)} ص${src.printed_page ?? src.page}` : ''}`
                    : 'لا يوجد اشتراط موثق لهذا البند'}</span>
                  {st && <Chip status={st}>{r && v !== was && uiOf(result?.base.results.find((b) => b.metric === c.metric)?.status ?? null) !== st
                    ? (st === 'ok' ? 'صار متوافقًا' : st === 'bad' ? 'يتجاوز الحد' : 'يحتاج تفسير') : undefined}</Chip>}
                </div>
              </div>
            )
          })}
        </div>

        <aside className="o-card o-impact">
          <b>أثر التغيير</b>
          <div aria-live="polite">
            {loading && <div className="o-muted o-small">جاري المقارنة…</div>}
            {error && <div className="alert bad" role="alert">{error}</div>}
            {!loading && !error && changes.length === 0 && <div className="o-muted o-small o-im-empty">لا تغيير بعد. حرّك أي قيمة لترى أثرها.</div>}
            {changes.map((d) => {
              const b = uiOf(d.status_before), a = uiOf(d.status_after)
              return (
                <div key={d.metric} className="o-im-row">
                  <span>{d.label}</span>
                  {b && a && b !== a ? <><Chip status={b} /><span aria-hidden="true">←</span><Chip status={a} /></>
                    : <><span className="o-muted">{withUnit(d.value_before, d.unit)}</span><span aria-hidden="true">←</span><b>{withUnit(d.value_after, d.unit)}</b></>}
                </div>
              )
            })}
          </div>
          {result && changes.length > 0 && <div className="o-small o-muted">{result.diff_summary}</div>}
          {fits === false && <div className="o-note warn o-small">مساحة الدور الأرضي أكبر من المتاح داخل الارتدادات، فرُسم المبنى بحدودها.</div>}
          <div className="o-im-actions">
            <button type="button" className="o-btn o-grow" disabled={same} onClick={() => onAdopt(variant)}>اعتمد البديل</button>
            <button type="button" className="o-btn ghost" disabled={same} onClick={() => setVariant(base)}>تراجع</button>
          </div>
        </aside>
      </div>
    </div>
  )
}
