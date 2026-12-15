import type { CheckResponse } from '../../api/check'
import type { ParcelInfo } from '../../api/parcel'
import type { ProjectInput } from '../project-form/useProjectInput'
import type { Conflict } from '../agent/model'

/** Everything the printable report shows. Kept in this tab's memory only: never sent or saved anywhere. */
export interface ReportData {
  check: CheckResponse
  project: ProjectInput
  info: ParcelInfo | null
  parcelLabel: string
  mapImage: string | null
  createdAt: string
  /** real conflicts between guides, referred to the competent authority (from /api/analyze) */
  conflicts?: Conflict[]
  /** the agent's audit trail (from /api/analyze) */
  auditTrail?: string[]
}

let current: ReportData | null = null
export const setReport = (r: ReportData) => { current = r }
export const getReport = () => current
