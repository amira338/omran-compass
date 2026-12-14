import { useEffect, useMemo, useRef, useState } from 'react'
import type * as GeoJSON from 'geojson'
import type { SiteConditions } from '../../api/check'
import type { Change, Side, WhatIfRequest } from '../../api/whatif'
import type { ProjectInput } from '../project-form/useProjectInput'
import { StatusChip } from '../results/status'
import { useWhatIf } from './useWhatIf'

type Key = 'building_height_m' | 'floors' | 'front' | 'side' | 'rear' | 'built_footprint_m2' | 'parking_spaces'
interface Control { key: Key; label: string; unit: string; min: number; max: number; step: number }

const CHANGE: Record<Change, { icon: string; cls: string }> = {
  better: { icon: '▲', cls: 'ok' },
  worse: { icon: '▼', cls: 'bad' },
  same: { icon: '=', cls: 'plain' },
}

const fmt = (n: number | null) => (n == null ? '—' : n.toLocaleString('ar-SA-u-nu-latn', { maximumFractionDigits: 2 }))

const read = (p: ProjectInput, k: Key): number =>
  k === 'front' || k === 'side' || k === 'rear' ? p.setbacks_m[k] : p[k]

/** Change one value of the scenario. The total floor area follows footprint × floors when it did in the original. */
function write(p: ProjectInput, k: Key, v: number, derivedTotal: boolean): ProjectInput {
  const next: ProjectInput = k === 'front' || k === 'side' || k === 'rear'
    ? { ...p, setbacks_m: { ...p.setbacks_m, [k]: v } }
    : { ...p, [k]: v }
  next.total_floor_area_m2 = derivedTotal
    ? next.built_footprint_m2 * next.floors
    : Math.max(next.total_floor_area_m2, next.built_footprint_m2)
  return next
}

interface Props {
  /** the project in the main form (validated), or null while it is incomplete */
  base: ProjectInput | null
  geometry: GeoJSON.Polygon | null
  frontSide: Side | null
  conditions: SiteConditions
  parcelArea: number | null | undefined
  /** copy the scenario into the main form */
  onAdopt: (p: ProjectInput) => void
  /** the scenario as a block for the map, or null when the panel closes */
  onBuilding: (f: GeoJSON.Feature | null) => void
}

export default function WhatIfPanel({ base, geometry, frontSide, conditions, parcelArea, onAdopt, onBuilding }: Props) {
  const [variant, setVariant] = useState<ProjectInput | null>(null)
  const open = !!variant
  const derivedTotal = !!base && base.total_floor_area_m2 === base.built_footprint_m2 * base.floors

  const request = useMemo<WhatIfRequest | null>(() => (open && base && geometry
    ? { parcel_geometry: geometry, base, variant: variant!, conditions, front_side: frontSide } : null),
  [open, base, geometry, variant, conditions, frontSide])
  const { result, error, loading } = useWhatIf(request)

  useEffect(() => { onBuilding(open ? (result?.variant_building ?? null) : null) }, [open, result, onBuilding])
  // the parcel went away (redrawn, mode switched): close the scenario. While the main form is being
  // edited the scenario stays, and the comparison waits until the form is valid again.
  useEffect(() => { if (!geometry) setVariant(null) }, [geometry])

  const controls: Control[] = useMemo(() => {
    const b = base
    const area = Math.max(parcelArea ?? 0, b?.built_footprint_m2 ?? 0, 100)
    return [
      { key: 'building_height_m', label: 'ارتفاع المبنى', unit: 'م', min: 3, max: Math.max(120, (b?.building_height_m ?? 0) * 2), step: 0.5 },
      { key: 'floors', label: 'عدد الأدوار', unit: 'دور', min: 1, max: Math.max(30, (b?.floors ?? 0) * 2), step: 1 },
      { key: 'front', label: 'الارتداد الأمامي', unit: 'م', min: 0, max: 20, step: 0.5 },
      { key: 'side', label: 'الارتداد الجانبي', unit: 'م', min: 0, max: 20, step: 0.5 },
      { key: 'rear', label: 'الارتداد الخلفي', unit: 'م', min: 0, max: 20, step: 0.5 },
      { key: 'built_footprint_m2', label: 'مساحة الدور الأرضي', unit: 'م²', min: 10, max: Math.round(area), step: 10 },
      { key: 'parking_spaces', label: 'عدد المواقف', unit: 'موقف', min: 0, max: Math.max(100, (b?.parking_spaces ?? 0) * 3), step: 1 },
    ]
  }, [base, parcelArea])

  const set = (c: Control, raw: string) => {
    const n = Number(raw.replace(/[٠-٩]/g, (d) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(d))).replace('٫', '.'))
    if (!Number.isFinite(n) || !variant) return
    const v = Math.min(Math.max(c.step === 1 ? Math.round(n) : n, c.min), c.max)
    setVariant(write(variant, c.key, v, derivedTotal))
  }

  const same = !!base && !!variant && JSON.stringify(base) === JSON.stringify(variant)
  const fits = result?.variant_building?.properties.fits

  return (
    <section className="card stack whatif" aria-labelledby="wi-title">
      <div className="card-title" id="wi-title">٥. ماذا لو؟</div>
      {!open ? (
        <>
          <div className="muted">جرّب تعديل مشروعك دون أن تغيّر بياناته الأصلية، وشاهد أثر كل تعديل على نتيجة الفحص وعلى الخريطة.</div>
          <button type="button" className="btn ghost block" disabled={!base || !geometry} onClick={() => base && setVariant(base)}>
            انسخ مشروعي كبديل للتجربة</button>
          {(!base || !geometry) && <div className="muted">ارسم القطعة وأكمل بيانات المشروع أولاً.</div>}
        </>
      ) : (
        <>
          <div className="wi-controls">
            {controls.map((c) => {
              const v = read(variant!, c.key), was = base ? read(base, c.key) : v
              const id = `wi-${c.key}`
              return (
                <div key={c.key} className={`wi-row ${v !== was ? 'changed' : ''}`}>
                  <label htmlFor={id}>{c.label}
                    {v !== was && <span className="muted"> (الأصل {fmt(was)})</span>}</label>
                  <input id={id} type="range" min={c.min} max={c.max} step={c.step} value={v}
                    aria-valuetext={`${fmt(v)} ${c.unit}`} onChange={(e) => set(c, e.target.value)} />
                  <NumBox value={v} label={`${c.label} (${c.unit})`} unit={c.unit} decimal={c.step !== 1}
                    onValue={(raw) => set(c, raw)} />
                </div>
              )
            })}
          </div>

          <div className="wi-status" aria-live="polite">
            {loading ? <span className="muted">جاري المقارنة...</span>
              : error ? <div className="alert bad" role="alert">{error}</div>
              : result && <b>{result.diff_summary}</b>}
          </div>
          {fits === false && (
            <div className="alert warn-box">مساحة الدور الأرضي في البديل أكبر من المساحة المتاحة داخل ارتداداته
              ({fmt(result!.variant_building!.properties.setback_area_m2)} م²)، فرُسم المبنى بحدود الارتدادات.</div>
          )}

          {result && (
            <div className="table-wrap">
              <table className="wi-table">
                <caption className="sr-only">مقارنة الأصل والبديل لكل بند</caption>
                <thead><tr><th scope="col">البند</th><th scope="col">الأصل</th><th scope="col">البديل</th><th scope="col">التغيير</th></tr></thead>
                <tbody>
                  {result.diff.map((d) => {
                    const c = CHANGE[d.change]
                    const unit = d.unit ? ` ${d.unit}` : ''
                    return (
                      <tr key={d.metric} className={d.change !== 'same' ? `row-${c.cls}` : ''}>
                        <th scope="row">{d.label}</th>
                        <td><StatusChip status={d.status_before} compact /><div className="num muted">{fmt(d.value_before)}{d.value_before != null && unit}</div></td>
                        <td><StatusChip status={d.status_after} compact /><div className="num muted">{fmt(d.value_after)}{d.value_after != null && unit}</div></td>
                        <td><span className={`change ${c.cls}`}><span aria-hidden="true">{c.icon} </span>{d.change_ar}</span></td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          <div className="grid-2">
            <button type="button" className="btn" disabled={same || !variant} onClick={() => variant && onAdopt(variant)}>اعتمد البديل</button>
            <button type="button" className="btn ghost" disabled={same} onClick={() => base && setVariant(base)}>أعد للأصل</button>
          </div>
          <button type="button" className="btn ghost block" onClick={() => setVariant(null)}>أغلق التجربة</button>
          <div className="muted">المقارنة بقواعد ثابتة، تُعاد تلقائيًا بعد كل تعديل، ولا تُحفظ. {result?.disclaimer}</div>
        </>
      )}
    </section>
  )
}

/** A number box that keeps what is being typed (e.g. "2.") and shows Latin digits like the main form. */
function NumBox({ value, label, unit, decimal, onValue }:
  { value: number; label: string; unit: string; decimal: boolean; onValue: (raw: string) => void }) {
  const [text, setText] = useState(String(value))
  const focused = useRef(false)
  useEffect(() => { if (!focused.current) setText(String(value)) }, [value])
  return (
    <div className="unit-input wi-num">
      <input type="text" dir="ltr" inputMode={decimal ? 'decimal' : 'numeric'} autoComplete="off" aria-label={label}
        value={text}
        onFocus={() => { focused.current = true }}
        onBlur={() => { focused.current = false; setText(String(value)) }}
        onChange={(e) => { setText(e.target.value); if (e.target.value.trim()) onValue(e.target.value) }} />
      <span className="unit" aria-hidden="true">{unit}</span>
    </div>
  )
}
