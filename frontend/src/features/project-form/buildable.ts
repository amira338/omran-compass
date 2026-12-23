import type { LngLat } from '../map/MapView'

/* The largest ground floor the parcel allows once the user's setbacks are taken off: an estimate for the
   project form, not a rule. Each edge of the parcel is moved inwards by its setback (front on the edge(s)
   facing the street, rear on the opposite edge(s), side on the rest) and the parcel is clipped by it.
   Coordinates go to a local metric plane around the parcel (east/north metres); over a parcel this is
   accurate to well under a centimetre. For a convex parcel the result is exact; a parcel with an inward
   corner is clipped the same way and marked approximate. */

export type Dir = 'N' | 'E' | 'S' | 'W'
type P = [number, number]
export interface Setbacks { front: number; side: number; rear: number }
export type EdgeRole = 'front' | 'side' | 'rear'
export interface Buildable { area: number; ring: P[]; roles: EdgeRole[]; approximate: boolean }

const R = 6371008.8
const AZ: Record<Dir, number> = { N: 0, E: 90, S: 180, W: 270 }

const signedArea = (pts: P[]) => pts.reduce((a, p, i) => {
  const q = pts[(i + 1) % pts.length]
  return a + p[0] * q[1] - q[0] * p[1]
}, 0) / 2

export const polygonArea = (pts: P[]) => Math.abs(signedArea(pts))

/** WGS84 corners → metres east/north of the first corner (closing point dropped). */
export function toLocal(ring: LngLat[]): P[] {
  const pts = ring.length > 1 && ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1]
    ? ring.slice(0, -1) : ring
  if (!pts.length) return []
  const lat0 = (pts.reduce((a, p) => a + p[1], 0) / pts.length) * Math.PI / 180
  const [x0, y0] = pts[0]
  return pts.map(([x, y]) => [((x - x0) * Math.PI / 180) * Math.cos(lat0) * R, ((y - y0) * Math.PI / 180) * R])
}

const angleDiff = (a: number, b: number) => { const d = Math.abs(a - b) % 360; return d > 180 ? 360 - d : d }

/** front / rear / side for each edge i (from corner i to i+1) of a counter-clockwise ring. */
export function edgeRoles(pts: P[], street: Dir): EdgeRole[] {
  const az = pts.map((p, i) => {
    const q = pts[(i + 1) % pts.length]
    const nx = q[1] - p[1], ny = -(q[0] - p[0]) // outward normal of a CCW ring
    return (Math.atan2(nx, ny) * 180 / Math.PI + 360) % 360 // compass azimuth: 0 = north, 90 = east
  })
  const pick = (dir: number) => {
    const diffs = az.map((a) => angleDiff(a, dir))
    const near = diffs.map((d, i) => (d <= 45 ? i : -1)).filter((i) => i >= 0)
    return new Set(near.length ? near : [diffs.indexOf(Math.min(...diffs))])
  }
  const front = pick(AZ[street])
  const rear = pick((AZ[street] + 180) % 360)
  return az.map((_, i) => (front.has(i) ? 'front' : rear.has(i) && !front.has(i) ? 'rear' : 'side'))
}

/** Keep the part of the polygon at least d metres inside the line a→b (Sutherland–Hodgman, one half-plane). */
function clip(poly: P[], a: P, b: P, d: number): P[] {
  const len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1
  // inward unit normal of a CCW edge is to the left: (-dy, dx)
  const nx = -(b[1] - a[1]) / len, ny = (b[0] - a[0]) / len
  const s = (p: P) => (p[0] - a[0]) * nx + (p[1] - a[1]) * ny - d // >= 0 means kept
  const out: P[] = []
  for (let i = 0; i < poly.length; i++) {
    const p = poly[i], q = poly[(i + 1) % poly.length]
    const sp = s(p), sq = s(q)
    if (sp >= 0) out.push(p)
    if ((sp >= 0) !== (sq >= 0)) {
      const t = sp / (sp - sq)
      out.push([p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])])
    }
  }
  return out
}

const isConvex = (pts: P[]) => {
  let sign = 0
  for (let i = 0; i < pts.length; i++) {
    const a = pts[i], b = pts[(i + 1) % pts.length], c = pts[(i + 2) % pts.length]
    const z = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
    if (Math.abs(z) < 1e-9) continue
    if (sign === 0) sign = Math.sign(z)
    else if (Math.sign(z) !== sign) return false
  }
  return true
}

/** Works on local metric corners (any order); see buildableFromLngLat for map corners. */
export function buildable(local: P[], street: Dir, sb: Setbacks): Buildable | null {
  if (local.length < 3) return null
  const pts = signedArea(local) < 0 ? [...local].reverse() : local
  const roles = edgeRoles(pts, street)
  let poly = pts
  for (let i = 0; i < pts.length && poly.length >= 3; i++) poly = clip(poly, pts[i], pts[(i + 1) % pts.length], sb[roles[i]])
  const area = poly.length >= 3 ? polygonArea(poly) : 0
  return { area, ring: poly, roles, approximate: !isConvex(pts) }
}

export const buildableFromLngLat = (ring: LngLat[], street: Dir, sb: Setbacks) => buildable(toLocal(ring), street, sb)
