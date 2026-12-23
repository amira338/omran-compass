import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { BrandMark, ThemeToggle, type Theme } from '../components/brand'
import { EXAMPLES } from '../features/examples'
import IsoCity, { IsoGlow, VB } from '../features/landing/IsoCity'
import '../features/landing/landing.css'

const STEPS = ['حدّد الأرض', 'جمع الأدلة السارية', 'استخرج الاشتراطات', 'وثّق كل رقم بمصدره', 'أحال التعارض ولم يحسمه']

const FACTS: [string, string][] = [
  ['كل رقم', 'بدليله ومادته وصفحته'],
  ['آخر نسخة', 'معتمدة فقط'],
  ['لا شيء', 'يُحفظ عنك'],
]

/* The three cards sit on the scene, each tied to the parcel by a thin line (scene coordinates, see IsoCity).
   Their content is what the analysis returns for the demo parcel P-002 (Wadi Hanifa, residential). */
const LINKS: { from: [number, number]; to: [number, number] }[] = [
  { from: [205, 150], to: [350, 362] },
  { from: [470, 214], to: [405, 362] },
  { from: [214, 486], to: [322, 450] },
]
const curve = ({ from: [a, b], to: [c, d] }: (typeof LINKS)[number]) =>
  `M${a} ${b}C${a + (c - a) * 0.5} ${b},${c} ${b + (d - b) * 0.4},${c} ${d}`

/** A small tilt of the scene that follows the pointer: transform only, at most once a frame. */
function useTilt() {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el || !matchMedia('(pointer: fine)').matches || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let raf = 0, x = 0, y = 0
    const move = (e: PointerEvent) => {
      const r = el.getBoundingClientRect()
      x = (e.clientX - r.left) / r.width - 0.5
      y = (e.clientY - r.top) / r.height - 0.5
      if (!raf) raf = requestAnimationFrame(() => {
        raf = 0
        el.style.transform = `perspective(1400px) rotateX(${(-y * 3).toFixed(2)}deg) rotateY(${(x * 4).toFixed(2)}deg)`
      })
    }
    const leave = () => { cancelAnimationFrame(raf); raf = 0; el.style.transform = '' }
    el.addEventListener('pointermove', move)
    el.addEventListener('pointerleave', leave)
    return () => { el.removeEventListener('pointermove', move); el.removeEventListener('pointerleave', leave); cancelAnimationFrame(raf) }
  }, [])
  return ref
}

/** A small sketch of the example: a row of lots, the parcel outlined (illustration, not a map). */
function MiniMap({ variant }: { variant: number }) {
  const hi = [5, 4, 0][variant]
  return (
    <svg viewBox="0 0 400 112" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <defs>
        <pattern id={`hh${variant}`} width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <line x1="0" y1="0" x2="0" y2="8" className="mm-hatch" strokeWidth="1.5" />
        </pattern>
      </defs>
      <rect width="400" height="112" className="mm-bg" />
      {Array.from({ length: 12 }, (_, k) => (
        <rect key={k} x={10 + (k % 6) * 64} y={8 + Math.floor(k / 6) * 52} width="56" height="44" rx="3"
          className={k === hi ? 'mm-parcel' : 'mm-lot'} />
      ))}
      {variant === 1 && <>
        <path d="M0 0 C40 30 20 80 60 112 L0 112Z" className="mm-wadi" />
        <path d="M150 0 L340 0 L340 112 L150 112Z" fill={`url(#hh${variant})`} className="mm-zone" />
      </>}
      {variant === 2 && <rect x="0" y="53" width="400" height="7" className="mm-road" />}
    </svg>
  )
}

export default function LandingPage({ theme, setTheme }: { theme: Theme; setTheme: (t: Theme) => void }) {
  const tilt = useTilt()
  return (
    <div className="o-landing lp">
      <header className="lp-nav">
        <Link to="/" className="o-brand">
          <BrandMark size={40} />
          <span><b>بوصلة العمران</b><small>وكيل قراءة الأدلة العمرانية · الرياض</small></span>
        </Link>
        <nav className="lp-links">
          <Link to="/guides">مكتبة الأدلة</Link>
          <Link to="/help">دليل المستخدم</Link>
          <Link to="/trust">موثوقية الوكيل</Link>
          <ThemeToggle theme={theme} onChange={setTheme} />
        </nav>
      </header>

      <main>
        <section className="lp-hero">
          <div className="lp-copy">
            <span className="lp-eyebrow"><i aria-hidden="true" />وكيل ذكي · استرشادي · لا نحفظ بياناتك</span>
            <h1>اعرف ما يسري على أرضك،<br /><em>ومن أين جاء.</em></h1>
            <p>حدّد أرضك، فيقرأ الوكيل الأدلة العمرانية السارية عليها، ويرسم غلاف البناء المسموح، ويوثّق كل اشتراط بالدليل والمادة والصفحة.
              وإذا تعارض دليلان، يحيلها للجهة المختصة ولا يحسمها.</p>
            <div className="lp-cta">
              <Link to="/analyze" className="o-btn o-btn-big">حلّل أرضك ←</Link>
              <Link to="/analyze?example=wadi" className="lp-ghost">جرّب مثالًا جاهزًا</Link>
            </div>
            <dl className="lp-facts">
              {FACTS.map(([a, b]) => <div key={a}><dt>{a}</dt><dd>{b}</dd></div>)}
            </dl>
          </div>

          <div className="lp-stage">
            <div className="lp-scene" ref={tilt}>
              <IsoCity />
              <IsoGlow />
              <svg className="lp-wires" viewBox={`0 0 ${VB.w} ${VB.h}`} aria-hidden="true">
                {LINKS.map((l, i) => (
                  <g key={i} className="lp-wire" style={{ animationDelay: `${2.35 + i * 0.25}s` }}>
                    <path d={curve(l)} pathLength={1} style={{ animationDelay: `${2.35 + i * 0.25}s` }} />
                    <circle cx={l.from[0]} cy={l.from[1]} r="3.5" /><circle cx={l.to[0]} cy={l.to[1]} r="3.5" />
                  </g>
                ))}
              </svg>

              <div className="lp-card c1">
                <b className="lp-card-h">الأدلة السارية</b>
                <div className="lp-row"><span>اشتراطات المباني السكنية</span><small>1446هـ</small></div>
                <div className="lp-row"><span>الكود العمراني · وادي حنيفة T5.2</span><small>2.0</small></div>
                <div className="lp-card-note">استُبعدت نسخة ملغاة: T5.2 (2.0)</div>
              </div>
              <div className="lp-card c2">
                <b className="lp-card-h">أهم الأرقام</b>
                <div className="lp-nums">
                  <div><b>2</b><small>أدوار</small></div>
                  <div><b>8 م</b><small>ارتداد أمامي</small></div>
                  <div><b>3,363</b><small>م² القطعة</small></div>
                </div>
              </div>
              <div className="lp-card c3 ref">
                <b className="lp-card-h"><i aria-hidden="true" />تعارض أُحيل للجهة المختصة</b>
                <div>منسوب الدور الأرضي · الوكيل لم يحسمه</div>
                <div className="lp-cite">دليل الوزارة: 0.3 م على الأقل · ص26</div>
                <div className="lp-cite">وادي حنيفة T5.2: 0.15 م على الأكثر · ص15</div>
              </div>
            </div>
            <div className="lp-caption">المشهد توضيحي، والأرقام من تحليل القطعة التجريبية P-002 في حي السفارات</div>
          </div>
        </section>

        <ol className="lp-steps" aria-label="كيف يعمل الوكيل">
          {STEPS.map((s, i) => (
            <li key={s} style={{ animationDelay: `${0.5 + i * 0.68}s` }}>
              <span className="lp-num" style={{ animationDelay: `${0.5 + i * 0.68}s` }}>
                <span className="n">{i + 1}</span><span className="ck" aria-hidden="true">✓</span>
              </span>
              <b>{s}</b>
            </li>
          ))}
        </ol>

        <section className="o-examples lp-examples" aria-labelledby="ex-title">
          <h2 id="ex-title">أو ابدأ بمثال جاهز</h2>
          <div className="o-ex-grid">
            {EXAMPLES.map((e, i) => (
              <Link key={e.id} to={`/analyze?example=${e.id}`} className="o-card o-ex">
                <div className="o-ex-map"><MiniMap variant={i} /></div>
                <div className="o-ex-body">
                  <b>{e.title}</b>
                  <div className="o-muted">{e.sub} · القطعة التجريبية {e.parcelId}</div>
                  <div className="o-ex-foot">
                    <span className={`o-chip ${e.chip.cls}`}><i />{e.chip.label}</span>
                    <span className="o-ex-go">جرّبها ←</span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        </section>
      </main>
    </div>
  )
}
