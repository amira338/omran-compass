/**
 * One guide in detail (/guides/:guideId?page=n&q=words): what it is, its versions, the verified numeric
 * requirements, where it applies, and the guide itself: every page as the original image beside its text,
 * with search inside the guide. Everything shown is the guide's own content; nothing is generated.
 */
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import {
  getGuide, getGuidePageText, guidePageImage, searchInGuide,
  type GuideDetail, type GuidePageText, type GuideRequirement, type GuideVersion, type InGuideHit, type Marks,
} from '../api'
import { Highlighted } from '../components/Highlighted'
import { landTypeLabel, sortLandTypes } from '../components/ui'

// only what helps the reader; no processing status (a collected guide shows no badge)
const STATUS: Record<string, { cls: string; label: string; hint: string }> = {
  verified: { cls: 'ok', label: 'اشتراطاته موثّقة', hint: 'قيمه الرقمية مستخرجة ومراجعة صفحة بصفحة، ويدخل في تحليل الأرض' },
  unavailable: { cls: 'warn', label: 'الملف غير متاح', hint: 'لم يمكن تنزيل الملف من مصدره الرسمي؛ افتحه من الرابط' },
}
const OPERATOR: Record<string, string> = { '<=': 'لا يزيد عن', '>=': 'لا يقل عن', '=': 'يساوي' }
const THUMBS = 15 // thumbnails shown around the current page

function versionText(g: { version: string; published: string | null }) {
  const v = g.version.trim()
  if (v.startsWith('منشور ')) return <>نُشر <bdi dir="ltr">{v.slice(6)}</bdi></>
  if (v.startsWith('تعديل')) return v
  return <>الإصدار {v}</>
}

/** text with the [start, end) spans wrapped in <mark> */
function Marked({ text, marks }: { text: string; marks: Marks }) {
  if (!marks.length) return <>{text}</>
  const out: ReactNode[] = []
  let at = 0
  marks.forEach(([a, b], i) => {
    if (a > at) out.push(text.slice(at, a))
    out.push(<mark key={i}>{text.slice(a, b)}</mark>)
    at = b
  })
  out.push(text.slice(at))
  return <>{out}</>
}

function Header({ g }: { g: GuideDetail }) {
  const st = STATUS[g.status]
  return (
    <header className="card gd-head">
      <div className="gd-head-main">
        <span className="gd-authority">{g.issuing_authority}</span>
        <h2 className="gd-title">{g.name}</h2>
        <div className="gd-meta">
          <span className="gd-ver">{versionText(g)}</span>
          {g.effective_date && <span>يسري من <bdi dir="ltr">{g.effective_date}</bdi></span>}
          {g.pages ? <span>{g.pages} صفحة</span> : null}
          <span className="gd-id"><bdi dir="ltr">{g.guide_id}</bdi></span>
        </div>
        {(st || g.superseded_by) && (
          <div className="gd-tags">
            {st && <span className={`badge ${st.cls}`} title={st.hint}>{st.label}</span>}
            {g.superseded_by && <span className="chip-flag bad">صدرت نسخة أحدث</span>}
          </div>
        )}
      </div>
      {g.source_url && (
        <a className="btn ghost gd-source" href={g.source_url} target="_blank" rel="noreferrer">المصدر الرسمي ↗</a>
      )}
    </header>
  )
}

function InGuideSearch({ g, q, onQuery, onOpen, page }: {
  g: GuideDetail; q: string; onQuery: (q: string) => void; onOpen: (n: number) => void; page: number
}) {
  const [draft, setDraft] = useState(q)
  const [res, setRes] = useState<{ total: number; results: InGuideHit[] } | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => setDraft(q), [q])
  useEffect(() => {
    if (!q.trim()) { setRes(null); return }
    let live = true
    setLoading(true); setError(null)
    searchInGuide(g.guide_id, q).then((r) => live && setRes(r))
      .catch((e: unknown) => live && (setRes(null), setError(e instanceof Error ? e.message : String(e))))
      .finally(() => live && setLoading(false))
    return () => { live = false }
  }, [g.guide_id, q])
  const submit = (e: FormEvent) => { e.preventDefault(); onQuery(draft.trim()) }

  return (
    <section className="card gd-search" aria-labelledby="gd-search-title">
      <div className="card-title" id="gd-search-title">ابحث داخل هذا الدليل</div>
      <form className="search" onSubmit={submit} role="search">
        <input value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="كلمات البحث داخل الدليل"
          placeholder="مثال: الارتداد، مواقف، الأدوار" />
        <button className="btn" disabled={loading}>{loading ? 'جاري البحث…' : 'بحث'}</button>
        {q && <button type="button" className="btn ghost" onClick={() => onQuery('')}>مسح</button>}
      </form>
      {error && <div className="alert bad" role="alert">{error}</div>}
      {res && (
        <>
          <div className="muted">{res.total === 0 ? 'لا توجد صفحة فيها كل الكلمات.' : `${res.total} ${res.total === 1 ? 'صفحة' : 'صفحات'} فيها كل الكلمات`}</div>
          {res.results.length > 0 && (
            <ol className="gd-hits">
              {res.results.map((h) => (
                <li key={h.page}>
                  <button type="button" className={`gd-hit${h.page === page ? ' on' : ''}`} onClick={() => onOpen(h.page)}>
                    <span className="gd-hit-page">ص{h.page}{h.printed_page && h.printed_page !== h.page ? ` (مطبوع ${h.printed_page})` : ''}</span>
                    <span className="gd-hit-count">{h.count} تطابق</span>
                    {h.quality === 'garbled' && <span className="chip-flag">نص مشوّه</span>}
                    <span className="gd-hit-text">{h.prefix && '… '}<Marked text={h.snippet} marks={h.marks} />{h.suffix && ' …'}</span>
                  </button>
                </li>
              ))}
            </ol>
          )}
        </>
      )}
    </section>
  )
}

function PageViewer({ g, page, q, onPage }: { g: GuideDetail; page: number; q: string; onPage: (n: number) => void }) {
  const total = g.pages ?? 1
  const [text, setText] = useState<GuidePageText | null>(null)
  const [error, setError] = useState<string | null>(null)
  // the URL of the page image that has loaded: compared with the shown one, so a cached image that loads
  // before the effects run still counts (a reset effect used to undo it and leave the boxes hidden)
  const [loadedSrc, setLoadedSrc] = useState('')
  const src = guidePageImage(g.guide_id, page, 1000)
  const imgLoaded = loadedSrc === src
  const [draft, setDraft] = useState(String(page))
  const firstBox = useRef<HTMLSpanElement>(null)
  const firstAnswer = useRef<HTMLDivElement>(null)
  useEffect(() => setDraft(String(page)), [page])
  // with a query, bring the coloured answer into view once the page image is there
  useEffect(() => {
    if (!imgLoaded || !text?.boxes.length) return
    firstBox.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    const body = firstAnswer.current?.closest('.gd-text-body') as HTMLElement | null
    const mark = body?.querySelector('.hl-answer') as HTMLElement | null
    if (body && mark) body.scrollTo({ top: mark.offsetTop - body.offsetTop - 40, behavior: 'smooth' })
  }, [imgLoaded, text])
  useEffect(() => {
    let live = true
    setError(null)
    getGuidePageText(g.guide_id, page, q).then((t) => live && setText(t))
      .catch((e: unknown) => live && (setText(null), setError(e instanceof Error ? e.message : String(e))))
    return () => { live = false }
  }, [g.guide_id, page, q])
  const go = (e: FormEvent) => {
    e.preventDefault()
    const n = parseInt(draft, 10)
    if (n >= 1 && n <= total) onPage(n)
    else setDraft(String(page))
  }
  const start = Math.max(1, Math.min(page - Math.floor(THUMBS / 2), total - THUMBS + 1))
  const thumbs = Array.from({ length: Math.min(THUMBS, total) }, (_, i) => start + i)
  const flag = text?.quality === 'empty' ? 'صفحة ممسوحة (صورة بلا نص)' : text?.quality === 'garbled' ? 'نص الصفحة مشوّه في الملف' : null

  return (
    <section className="card gd-viewer" aria-label="صفحات الدليل">
      <div className="gd-toolbar">
        <div className="gd-pager">
          <button type="button" className="btn ghost" onClick={() => onPage(page - 1)} disabled={page <= 1} aria-label="الصفحة السابقة">→</button>
          <form onSubmit={go} className="gd-goto">
            <span>صفحة</span>
            <input value={draft} onChange={(e) => setDraft(e.target.value.replace(/\D/g, ''))} inputMode="numeric" aria-label="رقم الصفحة" />
            <span>من {total}</span>
          </form>
          <button type="button" className="btn ghost" onClick={() => onPage(page + 1)} disabled={page >= total} aria-label="الصفحة التالية">←</button>
        </div>
        {text?.printed_page && text.printed_page !== page && <span className="muted">الرقم المطبوع على الصفحة: {text.printed_page}</span>}
        {flag && <span className="chip-flag">{flag}</span>}
        {g.source_url && <a className="link gd-open" href={`${g.source_url}#page=${page}`} target="_blank" rel="noreferrer">افتح الصفحة في الملف الرسمي ↗</a>}
      </div>

      <div className="gd-spread">
        <figure className="gd-image">
          <figcaption>الصفحة الأصلية</figcaption>
          <a href={guidePageImage(g.guide_id, page, 1600)} target="_blank" rel="noreferrer" title="افتح الصورة بحجم أكبر">
            {!imgLoaded && <div className="gd-img-wait">جاري تحميل الصفحة…</div>}
            <img key={`${g.guide_id}-${page}`} src={src} alt={`الصفحة ${page} من ${g.name}`}
              ref={(el) => { if (el?.complete && el.naturalWidth) setLoadedSrc(src) }}
              onLoad={() => setLoadedSrc(src)} className={imgLoaded ? '' : 'loading'} />
            {imgLoaded && text?.page === page && text.boxes.map(([x0, y0, x1, y1], i) => (
              <span key={i} ref={i === 0 ? firstBox : undefined} className="gd-box" aria-hidden="true"
                style={{ left: `${x0 * 100}%`, top: `${y0 * 100}%`, width: `${(x1 - x0) * 100}%`, height: `${(y1 - y0) * 100}%` }} />
            ))}
          </a>
          {text && text.boxes.length > 0 && <div className="gd-box-note"><span className="gd-box-key" /> المظلّل بالأصفر = نتيجة بحثك؛ أي لون آخر في الصفحة من تصميم الدليل نفسه</div>}
        </figure>
        <div className="gd-text">
          <div className="gd-text-head" ref={firstAnswer}>النص المستخرج{q && text?.marks.length ? <span className="muted"> · {text.marks.length} تطابق</span> : null}</div>
          {text && text.answer.length > 0 && (
            <div className="ans-box gd-answer">
              <div className="ans-label">الجواب في هذه الصفحة</div>
              {text.answer.map((a, i) => {
                const own = text.marks.filter(([s, e]) => s >= a.start && e <= a.end).map(([s, e]) => [s - a.start, e - a.start] as [number, number])
                return <p key={i}><Highlighted text={text.text.slice(a.start, a.end)} marks={own} /></p>
              })}
            </div>
          )}
          {error && <div className="alert bad">{error}</div>}
          {text && text.quality === 'empty' && (
            <div className="gd-empty">هذه الصفحة صورة ممسوحة لا تحمل نصًا قابلًا للاستخراج. اقرأها من الصورة المجاورة.</div>
          )}
          {text && text.quality !== 'empty' && (
            <div className={`gd-text-body${text.quality === 'garbled' ? ' garbled' : ''}`}>
              <Highlighted text={text.text} marks={text.marks} answer={text.answer.map((a) => [a.start, a.end] as [number, number])} />
            </div>
          )}
        </div>
      </div>

      <nav className="gd-thumbs" aria-label="مصغرات الصفحات">
        {start > 1 && <button type="button" className="gd-thumb-more" onClick={() => onPage(Math.max(1, start - THUMBS))}>…</button>}
        {thumbs.map((n) => (
          <button type="button" key={n} className={`gd-thumb${n === page ? ' on' : ''}`} onClick={() => onPage(n)}
            aria-label={`الصفحة ${n}`} aria-current={n === page ? 'page' : undefined}>
            <img src={guidePageImage(g.guide_id, n, 180)} alt="" loading="lazy" />
            <span>{n}</span>
          </button>
        ))}
        {start + THUMBS - 1 < total && <button type="button" className="gd-thumb-more" onClick={() => onPage(Math.min(total, start + THUMBS + Math.floor(THUMBS / 2)))}>…</button>}
      </nav>
    </section>
  )
}

function Versions({ versions }: { versions: GuideVersion[] }) {
  return (
    <section className="card gd-side" aria-labelledby="gd-ver-title">
      <div className="card-title" id="gd-ver-title">سجل الإصدارات</div>
      {versions.length <= 1 && <div className="muted">لا يوجد إصدار سابق أو لاحق مسجّل لهذا الدليل.</div>}
      <ol className="gd-timeline">
        {[...versions].reverse().map((v) => {
          const body = (
            <>
              <span className="gd-tl-ver">{versionText(v)}</span>
              <span className="muted">
                {v.latest ? 'الأحدث' : 'ألغته نسخة أحدث'}
                {v.status === 'verified' ? ' · موثّق' : v.status === 'unavailable' ? ' · الملف غير متاح' : ''}
              </span>
            </>
          )
          return (
            <li key={v.guide_id} className={`${v.current ? 'on' : ''}${v.latest ? ' latest' : ''}`}>
              {v.current ? <div className="gd-tl-item">{body}<span className="gd-tl-here">هذه الصفحة</span></div>
                : <Link className="gd-tl-item" to={`/guides/${encodeURIComponent(v.guide_id)}`}>{body}</Link>}
            </li>
          )
        })}
      </ol>
    </section>
  )
}

function Requirements({ reqs, other = [], onOpen }: { reqs: GuideRequirement[]; other?: GuideDetail['other_requirements']; onOpen: (n: number) => void }) {
  return (
    <section className="card gd-side" aria-labelledby="gd-req-title">
      <div className="card-title" id="gd-req-title">الاشتراطات الرقمية الموثّقة</div>
      {reqs.length + other.length === 0 ? (
        <div className="muted">لم تُستخرج قيم هذا الدليل بعد. النص كاملًا متاح للقراءة والبحث في الصفحات.</div>
      ) : (
        <table className="gd-req">
          <tbody>
            {reqs.map((r, i) => (
              <tr key={i}>
                <td>
                  <b>{r.label}</b>
                  {(r.note || r.when) && <div className="muted">{r.note ?? r.when}</div>}
                </td>
                <td className="gd-req-val">{r.operator ? `${OPERATOR[r.operator]} ` : ''}<span className="num">{r.value ?? '—'}</span>{r.unit ? ` ${r.unit}` : ''}</td>
                <td>{r.page && (
                  <button type="button" className="link gd-req-page" onClick={() => onOpen(r.page!)}
                    title={r.article ?? undefined}>ص{r.printed_page ?? r.page}</button>
                )}</td>
              </tr>
            ))}
            {other.map((r, i) => (
              <tr key={`o${i}`}>
                <td colSpan={2}>{r.text}</td>
                <td>{r.page && (
                  <button type="button" className="link gd-req-page" onClick={() => onOpen(r.page!)}
                    title={r.article ?? undefined}>ص{r.printed_page ?? r.page}</button>
                )}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}

function WhereItApplies({ g }: { g: GuideDetail }) {
  return (
    <section className="card gd-side" aria-labelledby="gd-where-title">
      <div className="card-title" id="gd-where-title">أين ينطبق</div>
      <dl className="gd-where">
        <dt>النطاق</dt><dd>{g.scope === 'special' ? `خاص بـ${g.area ?? 'نطاق محدد'}` : 'عام على المدينة'}</dd>
        <dt>ينطبق على</dt>
        <dd>
          {g.land_types.length ? (
            <span className="gd-tags">
              {sortLandTypes(g.land_types).map((t: string) => <span key={t} className="gd-tag">{landTypeLabel(t)}</span>)}
            </span>
          ) : '—'}
        </dd>
        {g.shelf === 'reference' && <><dt>في تحليل الأرض</dt><dd>لا، مرجع للقراءة</dd></>}
        {g.shelf === 'land' && g.status === 'verified' && <><dt>في تحليل الأرض</dt><dd>نعم، بقيمه الموثّقة</dd></>}
        {g.zone_ids.length > 0 && <><dt>رمز المنطقة</dt><dd><bdi dir="ltr">{g.zone_ids.map((z) => z.replace(/^Z-/, '')).join('، ')}</bdi></dd></>}
      </dl>
    </section>
  )
}

export default function GuideDetailPage() {
  const { guideId = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const [g, setG] = useState<GuideDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const q = params.get('q') ?? ''
  const total = g?.pages ?? 1
  const page = Math.min(Math.max(1, parseInt(params.get('page') ?? '1', 10) || 1), total)

  useEffect(() => {
    let live = true
    setG(null); setError(null)
    getGuide(guideId).then((d) => live && setG(d)).catch((e: unknown) => live && setError(e instanceof Error ? e.message : String(e)))
    return () => { live = false }
  }, [guideId])
  useEffect(() => { if (g) document.title = `${g.short_name ?? g.name} · بوصلة العمران` }, [g])

  const update = (next: { page?: number; q?: string }) => {
    const p = new URLSearchParams(params)
    if (next.page !== undefined) p.set('page', String(Math.min(Math.max(1, next.page), total)))
    if (next.q !== undefined) { if (next.q) p.set('q', next.q); else p.delete('q') }
    setParams(p, { replace: next.page !== undefined && next.q === undefined })
  }
  const openPage = (n: number) => {
    update({ page: n })
    document.querySelector('.gd-viewer')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
  const missing = useMemo(() => g && !g.has_file, [g])

  return (
    <div className="o-page">
      <header className="o-top">
        <Link to="/guides" className="o-crumb gd-crumb">مكتبة الأدلة</Link>
        <span className="o-muted">/</span>
        <span className="o-muted gd-crumb-name">{g ? (g.short_name ?? g.name) : guideId}</span>
      </header>
      <main className="o-page-body gd-page">
        {error && <div className="alert bad" role="alert">{error}</div>}
        {!g && !error && <div className="o-loading">جاري تحميل الدليل…</div>}
        {g && (
          <>
            <Header g={g} />
            <div className="gd-layout">
              <div className="gd-main">
                {missing ? (
                  <section className="card gd-missing">
                    <b>ملف هذا الدليل غير متاح للقراءة هنا.</b>
                    <p className="muted">{g.notes ?? 'لم يمكن تنزيل الملف من مصدره الرسمي.'} يمكنك فتحه من موقع الجهة المصدرة.</p>
                    {g.source_url && <a className="btn" href={g.source_url} target="_blank" rel="noreferrer">افتح المصدر الرسمي ↗</a>}
                  </section>
                ) : (
                  <>
                    <InGuideSearch g={g} q={q} page={page} onQuery={(nq) => update({ q: nq })} onOpen={openPage} />
                    <PageViewer g={g} page={page} q={q} onPage={(n) => update({ page: n })} />
                  </>
                )}
              </div>
              <aside className="gd-aside">
                <Versions versions={g.versions} />
                <Requirements reqs={g.requirements} other={g.other_requirements} onOpen={openPage} />
                <WhereItApplies g={g} />
              </aside>
            </div>
            <p className="muted gd-foot">الصفحات تُعرض من الملف الرسمي كما هو، والنص مستخرج منه آليًا وقد يختلف عن الصورة في الجداول. المرجع هو الملف الرسمي، والتقرير استرشادي.</p>
          </>
        )}
      </main>
    </div>
  )
}
