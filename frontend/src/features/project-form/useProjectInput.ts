import { useCallback, useMemo, useState } from 'react'

/** Mirrors ProjectInput in backend/app/core/schemas.py. Kept in memory only, never stored. */
export type LandUse = 'residential' | 'commercial' | 'mixed'
export interface ProjectInput {
  land_use: LandUse
  building_height_m: number
  floors: number
  setbacks_m: { front: number; side: number; rear: number }
  built_footprint_m2: number
  total_floor_area_m2: number
  units_count: number
  parking_spaces: number
}

export type NumField = 'building_height_m' | 'floors' | 'setback_front' | 'setback_side' | 'setback_rear'
  | 'built_footprint_m2' | 'total_floor_area_m2' | 'units_count' | 'parking_spaces'

/** What the inputs hold: text as typed, so a half-typed number is not lost. */
export type Draft = Record<NumField, string> & { land_use: LandUse }

// same limits and wording as the backend model; they only catch typing mistakes
const RULES: Record<NumField, { label: string; max: number; zero?: boolean; int?: boolean; optional?: boolean }> = {
  building_height_m: { label: 'ارتفاع المبنى', max: 300 },
  floors: { label: 'عدد الأدوار', max: 80, int: true },
  setback_front: { label: 'الارتداد الأمامي', max: 50, zero: true },
  setback_side: { label: 'الارتداد الجانبي', max: 50, zero: true },
  setback_rear: { label: 'الارتداد الخلفي', max: 50, zero: true },
  built_footprint_m2: { label: 'مساحة الدور الأرضي', max: 1_000_000 },
  total_floor_area_m2: { label: 'إجمالي مسطحات البناء', max: 1_000_000, optional: true },
  units_count: { label: 'عدد الوحدات', max: 2000, int: true },
  parking_spaces: { label: 'عدد المواقف', max: 10_000, zero: true, int: true },
}

const EMPTY: Draft = { land_use: 'residential', building_height_m: '', floors: '', setback_front: '',
  setback_side: '', setback_rear: '', built_footprint_m2: '', total_floor_area_m2: '',
  units_count: '', parking_spaces: '' }

/** Example values for the demo parcel P-002 (3,362 m²): a small residential block of 12 flats,
 *  editable, not a recommendation. */
export const EXAMPLE_P002: Partial<Draft> = { building_height_m: '12', floors: '3', setback_front: '6',
  setback_side: '3', setback_rear: '3', built_footprint_m2: '1500', total_floor_area_m2: '',
  units_count: '12', parking_spaces: '18' }

// accept Arabic-Indic digits and the Arabic decimal separator as typed on a phone
export const toNumber = (s: string): number | null => {
  const t = s.trim().replace(/[٠-٩]/g, (d) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(d))).replace('٫', '.')
  if (!t) return null
  const n = Number(t)
  return Number.isFinite(n) ? n : NaN
}

function check(field: NumField, raw: string): string | null {
  const r = RULES[field]
  const n = toNumber(raw)
  if (n === null) return r.optional ? null : `أدخل ${r.label}`
  if (Number.isNaN(n)) return `${r.label}: أدخل رقماً`
  if (n < 0 || (n === 0 && !r.zero)) return `${r.label} يجب أن يكون ${r.zero ? 'صفراً أو أكثر' : 'أكبر من صفر'}`
  if (n > r.max) return `${r.label} لا يمكن أن يزيد على ${r.max.toLocaleString('en')}؛ تأكد من القيمة`
  if (r.int && !Number.isInteger(n)) return `${r.label} يجب أن يكون عدداً صحيحاً`
  return null
}

export function useProjectInput(initial: Partial<Draft> = {}) {
  const [draft, setDraft] = useState<Draft>({ ...EMPTY, ...initial })
  const [touched, setTouched] = useState<Partial<Record<NumField, boolean>>>({})

  const set = useCallback(<K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => ({ ...d, [k]: v })), [])
  const touch = useCallback((k: NumField) => setTouched((t) => ({ ...t, [k]: true })), [])
  const fill = useCallback((values: Partial<Draft>) => { setDraft((d) => ({ ...d, ...values })); setTouched({}) }, [])

  const errors = useMemo(() => {
    const out: Partial<Record<NumField, string>> = {}
    for (const f of Object.keys(RULES) as NumField[]) {
      const e = check(f, draft[f])
      if (e) out[f] = e
    }
    const fp = toNumber(draft.built_footprint_m2), total = toNumber(draft.total_floor_area_m2)
    if (!out.total_floor_area_m2 && total != null && fp != null && !Number.isNaN(fp) && total < fp)
      out.total_floor_area_m2 = 'إجمالي مسطحات البناء لا يمكن أن يكون أقل من مساحة الدور الأرضي'
    return out
  }, [draft])

  /** The validated project, or null while any field is missing or wrong. */
  const value = useMemo<ProjectInput | null>(() => {
    if (Object.keys(errors).length) return null
    const n = (f: NumField) => toNumber(draft[f]) as number
    const footprint = n('built_footprint_m2'), floors = n('floors')
    return {
      land_use: draft.land_use, building_height_m: n('building_height_m'), floors,
      setbacks_m: { front: n('setback_front'), side: n('setback_side'), rear: n('setback_rear') },
      built_footprint_m2: footprint,
      total_floor_area_m2: toNumber(draft.total_floor_area_m2) ?? footprint * floors,
      units_count: n('units_count'), parking_spaces: n('parking_spaces'),
    }
  }, [draft, errors])

  return { draft, set, touch, touched, fill, errors, value }
}

export type ProjectInputState = ReturnType<typeof useProjectInput>

/** Computed in the browser from the parcel area the API returned; no rule is applied here.
 *  A field that has an error is left out, so a wrong entry never shows as a figure. */
export function derive(draft: Draft, parcelArea: number | null | undefined,
  errors: Partial<Record<NumField, string>> = {}) {
  const num = (f: NumField) => (errors[f] ? null : toNumber(draft[f]))
  const fp = num('built_footprint_m2'), floors = num('floors')
  const total = errors.total_floor_area_m2 ? null
    : toNumber(draft.total_floor_area_m2) ?? (fp != null && floors != null ? fp * floors : null)
  const ok = (x: number | null): x is number => x != null && Number.isFinite(x) && x > 0
  const units = num('units_count'), parking = num('parking_spaces')
  const parkingPerUnit = ok(units) && parking != null && Number.isFinite(parking) ? parking / units : null
  if (!parcelArea || parcelArea <= 0) return { coverage: null, far: null, total: ok(total) ? total : null, parkingPerUnit }
  return {
    coverage: ok(fp) ? (fp / parcelArea) * 100 : null,
    far: ok(total) ? total / parcelArea : null,
    total: ok(total) ? total : null,
    parkingPerUnit,
  }
}
