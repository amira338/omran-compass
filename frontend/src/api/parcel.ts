import type * as GeoJSON from 'geojson'

const BASE: string = import.meta.env.VITE_API_URL ?? ''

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

async function readError(res: Response): Promise<never> {
  let msg = `تعذر الاتصال بالخادم (HTTP ${res.status})`
  try {
    const body = await res.json()
    if (typeof body?.detail === 'string') msg = body.detail
  } catch { /* not JSON */ }
  throw new Error(msg)
}

export async function getParcelInfo(polygon: GeoJSON.Polygon): Promise<ParcelInfo> {
  const res = await fetch(`${BASE}/api/parcel/info`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ parcel_geometry: polygon }),
  })
  return res.ok ? res.json() : readError(res)
}

export async function getZones(): Promise<GeoJSON.FeatureCollection> {
  const res = await fetch(`${BASE}/api/zones`)
  return res.ok ? res.json() : readError(res)
}
