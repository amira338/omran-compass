const BASE: string = import.meta.env.VITE_API_URL ?? ''

/** Where a requirement is written in a guide. */
export interface Citation {
  guide_id: string
  guide_name: string
  short_name?: string | null
  article: string
  page: number
  printed_page?: number | null
}

export interface Requirement {
  metric: string
  value: number | null
  operator: '<=' | '>=' | '=' | string
  scope: 'general' | 'special' | string
  issuing_authority: string
  ambiguous: boolean
  note: string | null
  citation: Citation
  version?: string | null
  condition?: string | null
}

export type Verdict = 'متكامل' | 'متعارض' | 'يحتاج تفسير من الجهة المختصة'

/** One metric across the applicable guides: whether they agree, need interpretation, or truly conflict. */
export interface Finding {
  metric: string
  label: string
  verdict: Verdict
  governing_value: number | null
  governing_citation: Citation | null
  allowed_min: number | null
  allowed_max: number | null
  requirements: Requirement[]
  reason: string
}

export interface AnalyzeGuide {
  guide_id: string
  name: string
  short_name?: string | null
  version: string
  issuing_authority: string
  scope: 'general' | 'special' | string
  source_url?: string | null
}

/** Response of POST /api/analyze (the agent graph). Nothing is stored. */
export interface AnalyzeReport {
  parcel_id: string
  disclaimer: string
  guides: AnalyzeGuide[]
  findings: Finding[]
  audit_trail: string[]
  parcel?: { district?: { name: string } | null; area_m2?: number; approximate_zones?: string[] } | null
  newer_versions?: { guide_id: string; newer_id: string; newer_version: string; message: string }[]
  precedence_clauses?: { guide_id: string; guide_name: string; text: string; article: string; page: number }[]
}

export interface AnalyzeRequest {
  parcel_id?: string
  parcel_geometry?: unknown
  front_side?: string | null
  project_type: string
  street_width_m?: number | null
  unit_area_m2?: number | null
  has_courtyard?: boolean | null
  floors?: number | null
}

export async function analyzeParcel(body: AnalyzeRequest): Promise<AnalyzeReport> {
  const res = await fetch(`${BASE}/api/analyze`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (res.ok) return res.json()
  let msg = `تعذر الاتصال بالخادم (HTTP ${res.status})`
  try {
    const b = await res.json()
    if (typeof b?.detail === 'string') msg = b.detail
  } catch { /* not JSON */ }
  throw new Error(msg)
}
