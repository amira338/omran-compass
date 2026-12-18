import type { LngLat } from './MapView'

/* Edge lengths of a parcel from its corners (WGS84). Over a parcel a few tens of metres wide a local
   flat projection around the parcel is accurate to well under a centimetre; the area itself comes from
   the server (EPSG:32638). */

const R = 6371008.8
const rad = (d: number) => (d * Math.PI) / 180

export function distanceM(a: LngLat, b: LngLat) {
  const lat = rad((a[1] + b[1]) / 2)
  const dx = rad(b[0] - a[0]) * Math.cos(lat) * R
  const dy = rad(b[1] - a[1]) * R
  return Math.hypot(dx, dy)
}

export interface Edge { at: LngLat; length: number }

/** Each side of the ring (closing point optional) with its midpoint. */
export function edgesOf(ring: LngLat[]): Edge[] {
  const pts = ring.length > 1 && ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1]
    ? ring.slice(0, -1) : ring
  if (pts.length < 2) return []
  const n = pts.length === 2 ? 1 : pts.length
  return Array.from({ length: n }, (_, i) => {
    const a = pts[i], b = pts[(i + 1) % pts.length]
    return { at: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] as LngLat, length: distanceM(a, b) }
  })
}

const num = (x: number, d = 1) => x.toLocaleString('ar-SA-u-nu-latn', { maximumFractionDigits: d })
export const edgeText = (m: number) => `${num(m, m < 100 ? 1 : 0)} م`

/** «٢٥ × ٤٠ م · ١٬٠٠٠ م²» for a near-rectangle, otherwise «المحيط ١٣٠ م · ١٬٠٠٠ م²». */
export function dimensionsText(ring: LngLat[], area: number | null) {
  const e = edgesOf(ring).map((x) => x.length)
  const areaText = area != null ? `${num(area, 0)} م²` : null
  if (e.length === 4) {
    const near = (x: number, y: number) => Math.abs(x - y) <= 0.05 * Math.max(x, y)
    if (near(e[0], e[2]) && near(e[1], e[3])) {
      const w = (e[0] + e[2]) / 2, h = (e[1] + e[3]) / 2
      return [`${num(Math.min(w, h))} × ${num(Math.max(w, h))} م`, areaText].filter(Boolean).join(' · ')
    }
  }
  if (!e.length) return areaText
  return [`المحيط ${num(e.reduce((a, b) => a + b, 0), 0)} م`, areaText].filter(Boolean).join(' · ')
}
