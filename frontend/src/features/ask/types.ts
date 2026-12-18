/** «اسأل البوصلة»: the shape of POST /api/ask (backend/app/rag/ask.py). */

export type AskStatus = 'answered' | 'not_found' | 'out_of_scope'
/** llm: written by the model and checked; extractive: the guides' own text; faq: the platform's fixed help */
export type AskSource = 'llm' | 'extractive' | 'faq' | 'none'

export interface AskCitation {
  guide_id: string
  guide_title: string
  version: string | null
  clause: string | null
  /** PDF page index (what the guide page viewer uses) */
  page: number
  printed_page: number | null
  quote: string
  superseded: boolean
  /** table: a verified requirement record (read from that page); text: the indexed page text */
  kind: 'table' | 'text'
  scope: 'general' | 'special' | null
  area: string | null
}

export interface AskConflictItem {
  guide_id: string
  guide_title: string
  version: string | null
  scope: 'general' | 'special' | null
  issuing_authority: string | null
  value: string
  condition: string | null
  note: string | null
  clause: string | null
  page: number | null
  printed_page: number | null
}

export interface AskConflict {
  metric: string
  topic: string
  items: AskConflictItem[]
  authorities: string[]
  status: string
  note: string
}

export interface AskTrail {
  guides_searched: number
  passages_found: number
  latest_version_checked: boolean
  steps: string[]
}

export interface AskResponse {
  status: AskStatus
  answer_md: string
  citations: AskCitation[]
  conflicts: AskConflict[]
  source: AskSource
  trail: AskTrail
}

/** Where the question is asked from: only guide ids ever leave the page, never a parcel or a location. */
export interface AskContext {
  /** shown in the scope menu, e.g. «هذا الدليل» or «الأدلة السارية على قطعتك» */
  label: string
  guideIds: string[]
}

export type ChatTurn =
  | { id: number; role: 'user'; text: string }
  | { id: number; role: 'assistant'; answer: AskResponse }
  | { id: number; role: 'error'; text: string; question: string }
