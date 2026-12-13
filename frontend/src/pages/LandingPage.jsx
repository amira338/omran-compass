import { Link } from 'react-router-dom'

// Demo lots for the hero map: a grid of plots between four streets
function lotsPath() {
  const xs = [[0, 138], [162, 508], [532, 640]]
  const ys = [[0, 98], [122, 408], [432, 520]]
  let d = ''
  for (const [x0, x1] of xs) for (const [y0, y1] of ys)
    for (let x = x0 + 10; x + 90 <= x1 - 5; x += 100)
      for (let y = y0 + 10; y + 70 <= y1 - 5; y += 85)
        d += `M${x} ${y}h90v70h-90Z`
  return d
}
const LOTS = lotsPath()

// The three cards mirror the real result for demo parcel P-001
const RESULTS = [
  { label: 'الارتداد الأمامي', verdict: 'ok', text: 'متكامل', pos: { top: '5%', right: '4%' }, delay: '0s' },
  { label: 'نسبة البناء', verdict: 'warn', text: 'يحتاج تفسير', pos: { bottom: '20%', left: '4%' }, delay: '.45s' },
  { label: 'منسوب الدور الأرضي', verdict: 'bad', text: 'متعارض', pos: { bottom: '5%', right: '4%' }, delay: '.9s' },
]

const STEPS = [
  { n: '١', title: 'حدّد القطعة', body: 'برقمها أو من الخريطة، ويعرف الوكيل موقعها بدقة عبر الربط المكاني.' },
  { n: '٢', title: 'الأدلة السارية فقط', body: 'آخر نسخة معتمدة من كل دليل ينطبق على الموقع ونوع المشروع، والنسخ الملغاة تُستبعد.' },
  { n: '٣', title: 'تقرير موثّق', body: 'كل اشتراط بدليله ومادته وصفحته، مع سجل تدقيق يشرح سبب كل نتيجة.' },
]

function HeroScene() {
  return (
    <div className="hero-scene">
      <svg viewBox="0 0 640 520" aria-hidden="true">
        <path className="hs-road" d="M0 110H640M0 420H640M150 0V520M520 0V520" />
        <path className="hs-lot" d={LOTS} />
        <g className="an hit">
          <rect className="hs-parcel" x="380" y="300" width="90" height="70" />
          <rect className="hs-setback" x="390" y="310" width="70" height="50" />
        </g>
        <path className="an ray" d="M260 200L425 335" />
        <g className="an env">
          {/* allowed envelope: a box standing on the setback footprint */}
          <polygon className="hs-env-front" points="390,360 460,360 460,280 390,280" />
          <polygon className="hs-env-side" points="460,360 470,350 470,270 460,280" />
          <polygon className="hs-env-top" points="390,280 460,280 470,270 400,270" />
        </g>
        <circle className="hs-dial" cx="260" cy="200" r="82" />
        <path className="hs-ticks" d="M260 124V136M260 264V276M184 200H196M324 200H336" />
        <text className="hs-n" x="260" y="154" textAnchor="middle">ش</text>
        <g className="an needle">
          <path className="hs-needle" d="M260 140L270 200L250 200Z" />
          <path className="hs-tail" d="M260 260L270 200L250 200Z" />
        </g>
        <circle className="hs-hub" cx="260" cy="200" r="7" />
      </svg>
      {RESULTS.map((r) => (
        <div key={r.label} className="hero-card" style={{ ...r.pos, animationDelay: r.delay }}>
          <span className="hero-card-label">{r.label}</span>
          <span className={`badge ${r.verdict}`}>{r.text}</span>
        </div>
      ))}
    </div>
  )
}

export default function LandingPage() {
  return (
    <main className="landing">
      <section className="hero">
        <div className="hero-copy">
          <span className="hero-kicker">مساعد ذكي لاشتراطات البناء في الرياض</span>
          <h1>اعرف ما يسري على أرضك، <span className="hero-em">ومن أين جاء.</span></h1>
          <p>اختر قطعة الأرض، ويجمع لك الوكيل الأدلة العمرانية السارية عليها، ويستخرج اشتراطاتها، ويكشف ما يتعارض منها، مع ذكر الدليل والمادة والصفحة لكل حكم.</p>
          <div className="hero-actions">
            <Link to="/analyze" className="btn lg">ابدأ تحليل قطعة</Link>
            <Link to="/guides" className="btn ghost lg">تصفّح سجل الأدلة</Link>
          </div>
          <span className="muted">التقرير استرشادي، وأي تعارض يُحال إلى الجهة المختصة.</span>
        </div>
        <HeroScene />
      </section>
      <section className="steps" id="how">
        {STEPS.map((s) => (
          <div key={s.n} className="step card">
            <span className="step-n">{s.n}</span>
            <b>{s.title}</b>
            <span className="muted">{s.body}</span>
          </div>
        ))}
      </section>
    </main>
  )
}
