import type * as GeoJSON from 'geojson'
import { getEnvelope as post } from './client'
import type { LandUse } from '../features/project-form/useProjectInput'

// backend/app/api/envelope_route.py
export type Side = 'N' | 'E' | 'S' | 'W'
export interface ParcelProps { kind: 'parcel'; area_m2: number; front_side: Side }
export interface GuideEnvelopeProps {
  kind: 'guide' | 'combined'
  guide_id?: string | null
  guide_name: string
  height_m: number | null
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

export const getEnvelope = (body: Record<string, unknown>): Promise<EnvelopeResponse> => post(body)
