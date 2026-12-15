import type { CheckResponse } from '../../api/check'
import type { ParcelInfo } from '../../api/parcel'
import type { ProjectInput } from '../project-form/useProjectInput'

/** Everything the printable report shows. Kept in this tab's memory only: never sent or saved anywhere. */
export interface ReportData {
  check: CheckResponse
  project: ProjectInput
  info: ParcelInfo | null
  parcelLabel: string
  mapImage: string | null
  createdAt: string
}

let current: ReportData | null = null
export const setReport = (r: ReportData) => { current = r }
export const getReport = () => current
