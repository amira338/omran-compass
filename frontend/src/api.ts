/**
 * Everything the site asks the server (backend/app/api). One file: types of each response, and the
 * functions that call it. Nothing here stores anything about the user.
 */
import type * as GeoJSON from 'geojson'
import type { LandUse, ProjectInput } from './features/project-form/useProjectInput'

const BASE: string = import.meta.env.VITE_API_URL ?? ''

/** Turns a failed response into an Arabic error message. `onList` reads FastAPI's list of field errors. */
async function fail(res: Response, onList?: (detail: { msg?: string }[]) => string): Promise<never> {
  let msg = `تعذر الاتصال بالخادم (HTTP ${res.status})`
  try {
    const b = await res.json()
    if (typeof b?.detail === 'string') msg = b.detail
    else if (onList && Array.isArray(b?.detail)) msg = onList(b.detail)
  } catch { /* not JSON */ }
  throw new Error(msg)
}

async function post<T>(path: string, body: unknown, signal?: AbortSignal, onList?: (d: { msg?: string }[]) => string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal,
  })
  return res.ok ? res.json() : fail(res, onList)
}

async function get<T>(path: string, params: Record<string, string | number | undefined> = {}): Promise<T> {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') qs.append(k, String(v))
  const q = qs.toString()
  const res = await fetch(`${BASE}${path}${q ? `?${q}` : ''}`)
  return res.ok ? res.json() : fail(res)
}

export type Side = 'N' | 'E' | 'S' | 'W'

// ---------------------------------------------------------------- health

export interface Health {
  status: 'ok'
  llm_provider: string
  /** false when no API key / Ollama is not running: analysis still works, only AI text is missing */
  llm_available: boolean
  /** OFFLINE=true on the server: no request may leave the machine (no external basemap) */
  offline?: boolean
}

export const getHealth = () => get<Health>('/api/health')

let cachedHealth: Promise<Health | null> | null = null
/** /api/health once per page load; null when the server cannot be reached */
export function healthOnce(): Promise<Health | null> {
  cachedHealth ??= getHealth().catch(() => null)
  return cachedHealth
}

// ---------------------------------------------------------------- parcel

/** How far a zone's boundary can be trusted (property `data_quality` of each zone). */
export type DataQuality = 'official' | 'approximate' | 'synthetic' | 'unknown'

export interface ZoneHit {
  zone_id: string
  name: string
  data_quality: DataQuality
  guides: { guide_id: string; name: string; version: string; effective_date: string | null }[]
  overlap_m2: number
  overlap_pct: number
}

/** Response of POST /api/parcel/info (computed in EPSG:32638; nothing is stored). */
export interface ParcelInfo {
  area_m2: number
  perimeter_m: number
  centroid: [number, number]
  district: { name: string; name_en: string | null; source: string } | null
  zones: ZoneHit[]
  on_boundary: boolean
}

export const getParcelInfo = (polygon: GeoJSON.Polygon) =>
  post<ParcelInfo>('/api/parcel/info', { parcel_geometry: polygon })

export const getZones = () => get<GeoJSON.FeatureCollection>('/api/zones')

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const searchDistricts = (q: string) => get<any>('/api/districts', { q })

// ---------------------------------------------------------------- analyze (which guides apply)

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
  building_type?: string | null
  activity?: string | null
  activity_area_m2?: number | null
  area_code?: string | null
  units_count?: number | null
  total_floor_area_m2?: number | null
}

/** Choices of the project form that come from the guides (only what the analysis can really use). */
export interface ProjectOptions {
  activities: { key: string; label: string; group: string }[]
  areas: { zone_id: string; name: string; group: string }[]
}
/* GET /api/conflicts: the differences between the guides over the whole library */
export interface RegisterLimit { operator: string; value: number; note: string | null; exception: string | null; article: string; page: number; printed_page: number | null }
export interface RegisterSide { guide_id: string; name: string; limits: RegisterLimit[] }
export interface RegisterRow {
  cls: 'ref' | 'warn' | 'ok'; metric: string; label: string; unit: string; uses: string[]; needs: string | null; reason: string
  program: string; authority: string; general: RegisterSide; areas: RegisterSide[]
}
export interface PrecedenceClause { text: string; article: string; page: number; printed_page?: number; date_stated: boolean }
export interface ConflictRegister {
  rows: RegisterRow[]; clauses: Record<string, PrecedenceClause>
  guides_read: number; guides_compared: number; counts: Record<RegisterRow['cls'], number>
}
export const getConflicts = () => get<ConflictRegister>('/api/conflicts')

export const getProjectOptions = () => get<ProjectOptions>('/api/project-options')

export const analyzeParcel = (body: AnalyzeRequest) => post<AnalyzeReport>('/api/analyze', body)

// ---------------------------------------------------------------- check (the project against the guides)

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

// explain=true: same rule-based verdicts, plus a short explanation per result (What-if never asks for it)
export const checkProject = (body: CheckRequest) =>
  post<CheckResponse>('/api/check?explain=true', body, undefined,
    () => 'بيانات المشروع غير مكتملة أو غير صحيحة؛ راجع الحقول.')

// ---------------------------------------------------------------- what if?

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

interface ScenarioSide {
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
  base: ScenarioSide
  variant: ScenarioSide
  diff: MetricDiff[]
  diff_summary: string
  disclaimer: string
  variant_building?: GeoJSON.Feature<GeoJSON.Polygon, ScenarioBuildingProps> | null
}

export const runWhatIf = (body: WhatIfRequest, signal?: AbortSignal) =>
  post<WhatIfResponse>('/api/whatif', body, signal, (detail) => {
    const m = detail.map((d) => d.msg?.replace(/^Value error, /, '')).filter(Boolean)
    return m.length ? m.join('، ') : 'قيم البديل غير صحيحة.'
  })

// ---------------------------------------------------------------- 3D envelope (backend/app/api/envelope_route.py)

export interface ParcelProps { kind: 'parcel'; area_m2: number; front_side: Side }
export interface GuideEnvelopeProps {
  kind: 'guide' | 'combined'
  guide_id?: string | null
  guide_name: string
  height_m: number | null
  height_estimated: boolean // floors x 4 m: the guide limits floors, not metres
  footprint_area_m2: number
  notes: string[]
}
export type EnvelopeFeature = GeoJSON.Feature<GeoJSON.Polygon | GeoJSON.MultiPolygon, ParcelProps | GuideEnvelopeProps>
export type GuideFeature = GeoJSON.Feature<GeoJSON.Polygon | GeoJSON.MultiPolygon, GuideEnvelopeProps>
export interface EnvelopeResponse {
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

export const isParcel = (f: EnvelopeFeature): f is GeoJSON.Feature<GeoJSON.Polygon, ParcelProps> =>
  f.properties.kind === 'parcel'

export const getEnvelope = (body: Record<string, unknown>) => post<EnvelopeResponse>('/api/envelope', body)

// ---------------------------------------------------------------- guide text (RAG) and the guides library

/** A passage of a guide, as written in the guide (never generated). */
export interface GuidePassage {
  guide_id: string
  guide_name: string
  version: string | null
  page: number
  printed_page: number | null
  clause: string | null
  /** "garbled": the PDF's font map is broken, so the extracted text is not readable as is */
  text_quality: 'ok' | 'garbled'
  url: string | null
  pdf_url: string | null
  /** registry status of this guide version: verified / collected / unavailable */
  status?: string | null
  /** a newer version of the guide is registered */
  superseded?: boolean
  /** the rule engine uses this version (verified, newer version not verified yet) */
  in_use?: boolean
}
export interface Quote extends GuidePassage { text: string; method: 'page' | 'search' }
export interface SearchHit extends GuidePassage {
  snippet: string
  score: number
  /** 'table': the page was found through its verified requirement table only (it may have no readable text) */
  kind?: 'text' | 'table'
  /** the verified requirements of this page that led to it */
  table?: { text: string; value: string; clause: string }[]
  /** the 1-3 sentences or table rows of the page that best answer the query, as written in the guide */
  answer?: { text: string; marks: [number, number][] }[]
  /** the whole page text, with the answer spans and the search words in it */
  page_text?: string
  answer_spans?: [number, number][]
  page_marks?: [number, number][]
}

export const getQuote = (guide: string, page: number, q: string) =>
  get<Quote>('/api/sources/quote', { guide, page, q })

/** versions 'current' (default): superseded versions left out, except those the rule engine still uses */
export const searchGuides = (q: string, guide?: string, k = 8, versions: 'current' | 'all' = 'current') =>
  get<{ query: string; results: SearchHit[]; indexed_chunks: number }>('/api/search', { q, guide, k, versions })

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const listGuides = () => get<any>('/api/guides')
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const addGuide = (g: unknown) => post<any>('/api/guides', g)

// ---------------------------------------------------------------- one guide in detail (/guides/:id)

/** [start, end) character spans to highlight in a text */
export type Marks = [number, number][]

export interface GuideVersion {
  guide_id: string
  name: string
  version: string
  published: string | null
  effective_date: string | null
  status: 'verified' | 'collected' | 'unavailable'
  has_file: boolean
  current: boolean
  latest: boolean
}

export interface GuideRequirement {
  metric: string
  label: string
  unit: string
  value: number | null
  operator: '<=' | '>=' | '=' | null
  when: string | null
  note: string | null
  applies_to: string[]
  article: string | null
  page: number | null
  printed_page: number | null
}

export interface GuideDetail {
  guide_id: string
  name: string
  short_name: string | null
  version: string
  effective_date: string | null
  published: string | null
  supersedes: string | null
  superseded_by: string | null
  issuing_authority: string
  scope: 'general' | 'special'
  area: string | null
  applies_to: string[]
  land_types: string[]
  zone_ids: string[]
  shelf: 'land' | 'reference'
  status: 'verified' | 'collected' | 'unavailable'
  source_url: string | null
  notes: string | null
  pages: number | null
  has_file: boolean
  versions: GuideVersion[]
  related: GuideVersion[]
  requirements: GuideRequirement[]
  /** requirements in words, not comparable with the project form */
  other_requirements?: { text: string; article: string | null; page: number | null; printed_page: number | null }[]
  index: { chunks: number; empty_pages: number[]; garbled_pages: number[] } | null
}

export interface GuidePageText {
  page: number
  pages: number
  printed_page: number | null
  /** ok / empty (a scanned image, no text layer) / garbled (the PDF's font map is broken) */
  quality: 'ok' | 'empty' | 'garbled'
  text: string
  marks: Marks
  /** with a query: the answer sentences / table rows in `text` */
  answer: { start: number; end: number }[]
  /** where the answer is on the page image: [x0, y0, x1, y1] as fractions of the page width and height */
  boxes: [number, number, number, number][]
}

export interface InGuideHit {
  page: number
  printed_page: number | null
  count: number
  quality: 'ok' | 'garbled'
  snippet: string
  marks: Marks
  prefix: boolean
  suffix: boolean
}

export const getGuide = (id: string) => get<GuideDetail>(`/api/guides/${encodeURIComponent(id)}`)
export const getGuidePageText = (id: string, n: number, q = '') =>
  get<GuidePageText>(`/api/guides/${encodeURIComponent(id)}/pages/${n}/text`, { q })
export const searchInGuide = (id: string, q: string) =>
  get<{ query: string; terms: string[]; pages: number; total: number; results: InGuideHit[] }>(
    `/api/guides/${encodeURIComponent(id)}/search`, { q })
/** the original page as a PNG; w: 180 (thumbnail), 1000 (viewer) or 1600 (zoom) */
export const guidePageImage = (id: string, n: number, w: 180 | 1000 | 1600 = 1000) =>
  `${BASE}/api/guides/${encodeURIComponent(id)}/pages/${n}/image?w=${w}`
