import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { searchGuides, type GuidePassage, type SearchHit } from '../../api'
import { Highlighted } from '../../components/Highlighted'

/** Version badge: a superseded version shown in the results */
export function VersionBadge({ p }: { p: GuidePassage }) {
  if (!p.superseded) return null
  return p.in_use
    ? <span className="chip-flag" title="صدرت نسخة أحدث لم تُستخرج اشتراطاتها بعد، فالفحص ما زال يستعمل هذه النسخة">توجد نسخة أحدث</span>
    : <span className="chip-flag bad" title="هذه النسخة استُبدلت بنسخة أحدث ولا تُستعمل في الفحص">نسخة ملغاة</span>
}

/** One result: the verified numbers of the page if any, the answer sentences (the guide's own words), then the page, then the whole page text. */
function Hit({ h, q }: { h: SearchHit; q: string }) {
  const page = `ص${h.printed_page ?? h.page}`
  const to = `/guides/${encodeURIComponent(h.guide_id)}?page=${h.page}&q=${encodeURIComponent(q)}`
  const answer = h.answer ?? []
  const verified = h.table ?? []
  return (
    <li className="hit">
      <div className="hit-head">
        <b>{h.guide_name}</b>
        <span className="muted">{[h.clause, page].filter(Boolean).join(' · ')}</span>
        <VersionBadge p={h} />
        {h.text_quality === 'garbled' && <span className="chip-flag" title="بعض حروف الصفحة مشوّهة في الملف؛ الصورة الأصلية هي المرجع">نص الصفحة مشوّه في الملف</span>}
      </div>
      {verified.length > 0 && (
        <div className="ans-box">
          <div className="ans-label">رقم موثّق من {page}</div>
          {verified.map((r) => (
            <p key={r.text + r.value}>{r.text}{r.value && <> <b>({r.value})</b></>}</p>
          ))}
        </div>
      )}
      {answer.length > 0 ? (
        <div className="ans-box">
          <div className="ans-label">{verified.length > 0 ? 'من نص الصفحة نفسها' : `الجواب في الدليل، ${page}`}</div>
          {answer.map((a, i) => (
            <p key={i} className={h.text_quality === 'garbled' ? 'garbled' : ''}><Highlighted text={a.text} marks={a.marks} /></p>
          ))}
        </div>
      ) : h.kind === 'table' ? (
        <p className="muted">الصفحة صورة في الملف الرسمي ولا يوجد نص منسوخ منها. افتحها للتأكد.</p>
      ) : (
        <p className={h.text_quality === 'garbled' ? 'garbled' : ''}>{h.snippet}</p>
      )}
      <div className="hit-links">
        <Link className="btn ghost sm" to={to}>عرض الصفحة مع التلوين</Link>
        {h.pdf_url && <a className="link" href={h.pdf_url} target="_blank" rel="noreferrer">الملف الرسمي ↗</a>}
      </div>
      {h.page_text && (
        <details className="hit-page">
          <summary>نص الصفحة كاملًا</summary>
          <div className="hit-page-text"><Highlighted text={h.page_text} answer={h.answer_spans} marks={h.page_marks} /></div>
        </details>
      )}
    </li>
  )
}

/** Free-text search across the indexed guide texts (/api/search: BM25 + embeddings, fused by RRF). */
export default function GuideSearch() {
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<SearchHit[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [allVersions, setAllVersions] = useState(false)
  const [asked, setAsked] = useState('')

  const run = (e: FormEvent) => {
    e.preventDefault()
    if (!q.trim()) return
    setLoading(true); setError(null)
    searchGuides(q.trim(), undefined, 8, allVersions ? 'all' : 'current').then((r) => { setHits(r.results); setAsked(q.trim()) })
      .catch((err: unknown) => { setHits(null); setError(err instanceof Error ? err.message : String(err)) })
      .finally(() => setLoading(false))
  }

  return (
    <section className="card stack guide-search" aria-labelledby="gs-title">
      <div className="card-title" id="gs-title">ابحث في نصوص الأدلة</div>
      <form className="search" onSubmit={run} role="search">
        <input placeholder="مثال: الارتداد من المجاورين، مواقف السيارات للمحلات" value={q}
          aria-label="نص البحث" onChange={(e) => setQ(e.target.value)} />
        <button className="btn" disabled={loading}>{loading ? 'جاري البحث...' : 'بحث'}</button>
      </form>
      <label className="muted check-inline">
        <input type="checkbox" checked={allVersions} onChange={(e) => setAllVersions(e.target.checked)} />
        ابحث في النسخ الملغاة أيضًا
      </label>
      {error && <div className="alert bad" role="alert">{error}</div>}
      {hits && hits.length === 0 && <div className="muted">لا توجد نتائج.</div>}
      {hits && hits.length > 0 && (
        <ol className="search-hits">
          {hits.map((h) => <Hit key={`${h.guide_id}:${h.page}:${h.snippet.slice(0, 20)}`} h={h} q={asked} />)}
        </ol>
      )}
      <div className="muted">النتائج نصوص الأدلة كما هي، مرتبة بالبحث النصي والدلالي معًا. النسخ الملغاة مستبعدة إلا المستخدمة في الفحص. التقرير استرشادي.</div>
    </section>
  )
}
