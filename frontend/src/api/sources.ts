const BASE: string = import.meta.env.VITE_API_URL ?? ''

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
export interface SearchHit extends GuidePassage { snippet: string; score: number }

async function get<T>(path: string, params: Record<string, string | number | undefined>): Promise<T> {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') qs.append(k, String(v))
  const res = await fetch(`${BASE}${path}?${qs}`)
  if (res.ok) return res.json()
  let msg = `تعذر الاتصال بالخادم (HTTP ${res.status})`
  try {
    const b = await res.json()
    if (typeof b?.detail === 'string') msg = b.detail
  } catch { /* not JSON */ }
  throw new Error(msg)
}

export const getQuote = (guide: string, page: number, q: string) =>
  get<Quote>('/api/sources/quote', { guide, page, q })

/** versions 'current' (default): superseded versions left out, except those the rule engine still uses */
export const searchGuides = (q: string, guide?: string, k = 8, versions: 'current' | 'all' = 'current') =>
  get<{ query: string; results: SearchHit[]; indexed_chunks: number }>('/api/search', { q, guide, k, versions })
