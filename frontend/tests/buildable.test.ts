// Checks of the ground-floor estimate in the project form. Run: npm test (Node 22, no extra packages).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { buildable, buildableFromLngLat, edgeRoles } from '../src/features/project-form/buildable.ts'

const near = (a: number, b: number, tol = 1e-6) => assert.ok(Math.abs(a - b) <= tol, `${a} != ${b}`)
type P = [number, number]
// 20 m wide (east-west), 25 m deep (north-south); the street is on the south side
const rect: P[] = [[0, 0], [20, 0], [20, 25], [0, 25]]
const sb = { front: 6, side: 2, rear: 2 }

test('20 x 25 m rectangle, street south: (20-2-2) x (25-6-2) = 272 m2', () => {
  const r = buildable(rect, 'S', sb)!
  near(r.area, 272)
  assert.equal(r.approximate, false)
  near(r.area * 3, 816) // three equal floors
})

test('the corner order does not matter (clockwise ring)', () => {
  near(buildable([...rect].reverse(), 'S', sb)!.area, 272)
})

test('street on the east side turns the rectangle: (25-2-2) x (20-6-2) = 252 m2', () => {
  near(buildable(rect, 'E', sb)!.area, 21 * 12)
})

test('front, rear and side are found from the outward normals', () => {
  // edges of the CCW rectangle: south, east, north, west
  assert.deepEqual(edgeRoles(rect, 'S'), ['front', 'side', 'rear', 'side'])
  assert.deepEqual(edgeRoles(rect, 'N'), ['rear', 'side', 'front', 'side'])
})

test('setbacks bigger than the parcel leave nothing to build', () => {
  assert.equal(buildable(rect, 'S', { front: 15, side: 2, rear: 12 })!.area, 0)
})

test('a rectangle rotated 30 degrees keeps the same area', () => {
  const c = Math.cos(Math.PI / 6), s = Math.sin(Math.PI / 6)
  const rot = rect.map(([x, y]) => [x * c - y * s, x * s + y * c] as P)
  // its front edge now faces 210 degrees: still the closest to south
  near(buildable(rot, 'S', sb)!.area, 272)
})

test('an L-shaped parcel is marked approximate', () => {
  const L: P[] = [[0, 0], [30, 0], [30, 10], [10, 10], [10, 30], [0, 30]]
  assert.equal(buildable(L, 'S', { front: 0, side: 0, rear: 0 })!.approximate, true)
})

test('map corners (lng/lat near Riyadh) give the same answer as metres', () => {
  const lat = 24.7, lng = 46.6, R = 6371008.8
  const dLng = (m: number) => (m / (R * Math.cos(lat * Math.PI / 180))) * 180 / Math.PI
  const dLat = (m: number) => (m / R) * 180 / Math.PI
  const ring = rect.map(([x, y]) => [lng + dLng(x), lat + dLat(y)] as [number, number])
  near(buildableFromLngLat([...ring, ring[0]], 'S', sb)!.area, 272, 0.01)
})
