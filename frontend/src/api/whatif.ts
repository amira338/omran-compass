import type * as GeoJSON from 'geojson'
import type { ParcelInfo } from './parcel'
import type { CheckResult, CheckStatus, SiteConditions } from './check'
import type { ProjectInput } from '../features/project-form/useProjectInput'

const BASE: string = import.meta.env.VITE_API_URL ?? ''

export type Side = 'N' | 'E' | 'S' | 'W'
export type Change = 'better' | 'worse' | 'same'

export interface WhatIfRequest {
  parcel_geometry: GeoJSON.Polygon
  base: ProjectInput
  variant: ProjectInput
  conditions: SiteConditions
  front_side?: Side | null
}

export interface MetricDiff {
  metric: string
  label: string
  unit: string
  status_before: CheckStatus | null
  status_after: CheckStatus | null
  value_before: number | null
  value_after: number | null
  value_change: number | null
  change: Change
  change_ar: string
}

interface Side_ {
  results: CheckResult[]
  summary: Record<CheckStatus, number> & { total: number }
}

export interface ScenarioBuildingProps {
  kind: 'scenario'
  height_m: number
  footprint_m2: number
  declared_footprint_m2: number
  setback_area_m2: number
  fits: boolean
}

/** Response of POST /api/whatif: the same rule-based check run twice. Nothing is stored. */
export interface WhatIfResponse {
  parcel_info: ParcelInfo
  base: Side_
  variant: Side_
  diff: MetricDiff[]
  diff_summary: string
  disclaimer: string
  variant_building?: GeoJSON.Feature<GeoJSON.Polygon, ScenarioBuildingProps> | null
}

export async function runWhatIf(body: WhatIfRequest, signal?: AbortSignal): Promise<WhatIfResponse> {
  const res = await fetch(`${BASE}/api/whatif`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal,
  })
  if (res.ok) return res.json()
  let msg = `تعذر الاتصال بالخادم (HTTP ${res.status})`
  try {
    const b = await res.json()
    if (typeof b?.detail === 'string') msg = b.detail
    else if (Array.isArray(b?.detail)) {
      const m = b.detail.map((d: { msg?: string }) => d.msg?.replace(/^Value error, /, '')).filter(Boolean)
      msg = m.length ? m.join('، ') : 'قيم البديل غير صحيحة.'
    }
  } catch { /* not JSON */ }
  throw new Error(msg)
}
