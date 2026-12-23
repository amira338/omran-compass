import { useMemo } from 'react'

/* An isometric neighbourhood drawn as plain SVG (no WebGL): 3×3 blocks of buildings around the user's parcel,
   with the parcel outline, its setback line and the allowed building envelope. Original art, generated here.
   All motion is CSS (landing.css): the city rises back to front, the outline draws, the envelope rises. */

export const VB = { w: 700, h: 640 }
const K = 20
const C = Math.cos(Math.PI / 6) * K
const OX = 350, OY = 236

export type Pt = [number, number]
export const P = (x: number, y: number, z = 0): Pt => [OX + (x - y) * C, OY + (x + y) * 0.5 * K - z * K]
const poly = (pts: Pt[]) => 'M' + pts.map(([a, b]) => `${a.toFixed(1)} ${b.toFixed(1)}`).join('L') + 'Z'
const seg = (a: Pt, b: Pt) => `M${a[0].toFixed(1)} ${a[1].toFixed(1)}L${b[0].toFixed(1)} ${b[1].toFixed(1)}`

// the parcel (centre block) and the envelope inside its setbacks
export const LOT = { x: 7.6, y: 7.6, s: 4.6 }
const INSET = 0.7
export const ENV = { x: LOT.x + INSET, y: LOT.y + INSET, s: LOT.s - 2 * INSET, h: 3.6 }

function rng(seed: number) {
  // mulberry32: the same city on every load
  return () => {
    seed |= 0; seed = (seed + 0x6d2b79f5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

interface Building { key: string; depth: number; top: string; left: string; right: string; win: string }

function box(x0: number, y0: number, w: number, d: number, h: number) {
  const x1 = x0 + w, y1 = y0 + d
  return {
    top: poly([P(x0, y0, h), P(x1, y0, h), P(x1, y1, h), P(x0, y1, h)]),
    right: poly([P(x1, y0, 0), P(x1, y1, 0), P(x1, y1, h), P(x1, y0, h)]),
    left: poly([P(x0, y1, 0), P(x1, y1, 0), P(x1, y1, h), P(x0, y1, h)]),
  }
}

function city(): Building[] {
  const r = rng(7)
  const out: Building[] = []
  const tall = new Set(['0,0', '2,0', '0,2'])
  for (let bx = 0; bx < 3; bx++) for (let by = 0; by < 3; by++) {
    if (bx === 1 && by === 1) continue
    const ox = bx * 6.5 + 1, oy = by * 6.5 + 1
    for (let i = 0; i < 2; i++) for (let j = 0; j < 2; j++) {
      const x0 = ox + i * 2.6, y0 = oy + j * 2.6, s = 2.2
      const h = tall.has(`${bx},${by}`) && r() < 0.5 ? 4 + r() * 6 : 1 + r() * 1.2
      const f = box(x0, y0, s, s, h)
      // a few short window strokes on the two visible faces
      let win = ''
      if (r() < 0.75) {
        for (let z = 0.55; z < h - 0.35; z += 0.6) {
          for (const t of [0.4, 1.3]) {
            win += seg(P(x0 + s, y0 + t, z), P(x0 + s, y0 + t + 0.45, z))
            if (r() < 0.6) win += seg(P(x0 + t, y0 + s, z), P(x0 + t + 0.45, y0 + s, z))
          }
        }
      }
      out.push({ key: `${bx}${by}${i}${j}`, depth: x0 + y0 + s, ...f, win })
    }
  }
  return out.sort((a, b) => a.depth - b.depth)
}

const N = 19
function ground() {
  const g = 0.45 // thickness of the slab edge
  const lines: string[] = []
  for (let i = 2; i < N; i += 2) { lines.push(seg(P(i, 0), P(i, N)), seg(P(0, i), P(N, i))) }
  return {
    top: poly([P(0, 0), P(N, 0), P(N, N), P(0, N)]),
    right: poly([P(N, 0), P(N, N), P(N, N, -g), P(N, 0, -g)]),
    left: poly([P(0, N), P(N, N), P(N, N, -g), P(0, N, -g)]),
    grid: lines.join(''),
  }
}

export const lotPath = () => poly([P(LOT.x, LOT.y), P(LOT.x + LOT.s, LOT.y), P(LOT.x + LOT.s, LOT.y + LOT.s), P(LOT.x, LOT.y + LOT.s)])

export default function IsoCity() {
  const { blds, gr, env, sil, setback } = useMemo(() => {
    const { x, y, s, h } = ENV
    const x1 = x + s, y1 = y + s
    return {
      blds: city(),
      gr: ground(),
      env: {
        ...box(x, y, s, s, h),
        edges: [seg(P(x1, y), P(x1, y, h)), seg(P(x1, y1), P(x1, y1, h)), seg(P(x, y1), P(x, y1, h))].join(''),
        back: [seg(P(x, y), P(x1, y)), seg(P(x, y), P(x, y1)), seg(P(x, y), P(x, y, h))].join(''),
      },
      // the full envelope's outline: the rising box is clipped to it, so it grows out of the ground
      sil: poly([P(x, y, h), P(x1, y, h), P(x1, y), P(x1, y1), P(x, y1), P(x, y1, h)]),
      setback: poly([P(x, y), P(x1, y), P(x1, y1), P(x, y1)]),
    }
  }, [])
  const front = Math.max(...blds.map((b) => b.depth))
  const delay = (d: number) => ({ animationDelay: `${(0.08 + (d / front) * 0.95).toFixed(2)}s` })
  const envDepth = ENV.x + ENV.y + ENV.s
  const before = blds.filter((b) => b.depth <= envDepth), after = blds.filter((b) => b.depth > envDepth)
  const bld = (b: Building) => (
    <g key={b.key} className="iso-b" style={delay(b.depth)}>
      <path d={b.left} className="iso-l" /><path d={b.right} className="iso-r" /><path d={b.top} className="iso-t" />
      {b.win && <path d={b.win} className="iso-w" />}
    </g>
  )
  return (
    <svg className="iso" viewBox={`0 0 ${VB.w} ${VB.h}`} role="img"
      aria-label="رسم توضيحي لحي سكني، في وسطه قطعتك وحدودها وخط الارتداد وغلاف البناء المسموح">
      <defs>
        <clipPath id="iso-env-clip"><path d={sil} /></clipPath>
      </defs>
      <g className="iso-ground">
        <path d={gr.left} className="iso-gl" /><path d={gr.right} className="iso-gr" />
        <path d={gr.top} className="iso-gt" /><path d={gr.grid} className="iso-grid" />
      </g>
      {before.map(bld)}
      <path d={lotPath()} className="iso-lot" pathLength={1} />
      <path d={setback} className="iso-setback" />
      <g clipPath="url(#iso-env-clip)">
        <g className="iso-env">
          <path d={env.back} className="iso-env-back" />
          <path d={env.left} className="iso-env-f" /><path d={env.right} className="iso-env-f s" /><path d={env.top} className="iso-env-f t" />
          <path d={env.edges} className="iso-env-e" />
        </g>
      </g>
      {after.map(bld)}
    </svg>
  )
}

/** The parcel's glow, alone in its own layer so its slow pulse never repaints the city. */
export function IsoGlow() {
  return (
    <svg className="iso-glow" viewBox={`0 0 ${VB.w} ${VB.h}`} aria-hidden="true">
      <defs><filter id="iso-blur" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="6" /></filter></defs>
      <path d={lotPath()} className="iso-glow-p" filter="url(#iso-blur)" />
    </svg>
  )
}

