import type * as GeoJSON from 'geojson'
import type { ParcelInfo } from './parcel'
import type { ProjectInput } from '../features/project-form/useProjectInput'

const BASE: string = import.meta.env.VITE_API_URL ?? ''

export type CheckStatus = 'compliant' | 'conflict' | 'uncertain'

/** One requirement behind a check, with where it is written. */
export interface CheckSource {
  guide_id: string
  guide_name: string
  version: string | null
  issuing_authority: string | null
  article: string
  page: number
  printed_page: number | null
  url: string | null
  value: number | null
  operator: string
  applies_to: string[] | null
  condition: string | null
  note: string | null
  applies_certainly: boolean
  applicability_note: string | null
  passes: boolean | null
}

export interface CheckResult {
  metric: string
  label: string
  unit: string
  project_value: number | null
  limit: number | null
  operator: '<=' | '>=' | '=' | null
  margin: number | null
  status: CheckStatus
  status_ar: string
  audit: string
  sources: CheckSource[]
  /** only with ?explain=true: 2-3 plain sentences. "llm" text passed checks that it keeps the verdict and numbers */
  explanation?: { text: string; source: 'template' | 'llm'; source_ar: string } | null
  /** only with ?explain=true: a short excerpt of the binding source's page, as written in the guide */
  quote?: { text: string; guide_id: string; page: number; clause: string | null; text_quality: 'ok' | 'garbled' } | null
}

/** Facts some requirements depend on. Missing ones make those checks «غير مؤكد», never guessed. */
export interface SiteConditions {
  street_width_m?: number | null
  unit_area_m2?: number | null
  has_courtyard?: boolean | null
}

export interface CheckRequest {
  parcel_geometry: GeoJSON.Polygon
  project: ProjectInput
  conditions: SiteConditions
}

/** Response of POST /api/check. Rule-based only; nothing is stored. */
export interface CheckResponse {
  parcel_info: ParcelInfo
  guides: { guide_id: string; name: string; version: string; issuing_authority: string; url: string | null }[]
  results: CheckResult[]
  summary: Record<CheckStatus, number> & { total: number }
  not_covered: { metric: string; label: string }[]
  notes: string[]
  disclaimer: string
  /** only with ?explain=true: the analysis graph nodes that ran, in order */
  trail?: { node: string; detail: string; at: string }[]
  generated_at?: string
  /** fingerprints of the rule tables the verdicts came from */
  data_versions?: { file: string; sha256: string }[]
}

export async function checkProject(body: CheckRequest): Promise<CheckResponse> {
  // explain=true: same rule-based verdicts, plus a short explanation per result (What-if never asks for it)
  const res = await fetch(`${BASE}/api/check?explain=true`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (res.ok) return res.json()
  let msg = `تعذر الاتصال بالخادم (HTTP ${res.status})`
  try {
    const b = await res.json()
    if (typeof b?.detail === 'string') msg = b.detail
    else if (Array.isArray(b?.detail)) msg = 'بيانات المشروع غير مكتملة أو غير صحيحة؛ راجع الحقول.'
  } catch { /* not JSON */ }
  throw new Error(msg)
}
