import { Link } from 'react-router-dom'
import { BrandMark, ThemeToggle, type Theme } from '../components/brand'
import { EXAMPLES } from '../features/examples'

const HOW = [
  ['١', 'تحدد أرضك', 'من الخريطة أو ترسمها بيدك'],
  ['٢', 'الوكيل يجمع الأدلة السارية', 'حسب الموقع ونوع المشروع وآخر نسخة'],
  ['٣', 'يتحقق من كل رقم', 'كل اشتراط موثق بنص الدليل ومادته وصفحته'],
  ['٤', 'يحيل التعارض ولا يحسمه', 'للجهة المختصة، مع المصدر والصفحة'],
]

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
  return (
    <div className="o-landing">
      <header className="o-lt">
        <Link to="/" className="o-brand">
          <BrandMark size={42} />
          <span><b>بوصلة العمران</b><small>وكيل قراءة الأدلة العمرانية في الرياض</small></span>
        </Link>
        <nav className="o-lt-nav">
          <Link to="/guides">مكتبة الأدلة</Link>
          <Link to="/about">عن المنصة</Link>
          <ThemeToggle theme={theme} onChange={setTheme} />
        </nav>
      </header>

      <main>
        <section className="o-hero">
          <span className="o-chip ok o-hero-chip"><i />تقرير استرشادي · لا نحفظ بياناتك</span>
          <h1>اعرف ما يسري على أرضك،<br /><em>ومن أين جاء.</em></h1>
          <p>حدّد أرضك، والوكيل يقرأ لك الأدلة العمرانية السارية عليها، ويوثّق كل اشتراط باسم الدليل والمادة والصفحة.
            وإذا تعارض دليلان، يحيلها للجهة المختصة بدل ما يحسمها.</p>
          <Link to="/analyze" className="o-btn o-btn-big">حلّل أرضك ←</Link>
        </section>

        <section className="o-examples" aria-labelledby="ex-title">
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

        <section className="o-how" aria-label="كيف يعمل الوكيل">
          {HOW.map(([n, t, s]) => (
            <div key={n} className="o-how-step"><span>{n}</span><div><b>{t}</b><div className="o-muted">{s}</div></div></div>
          ))}
        </section>
      </main>
    </div>
  )
}
