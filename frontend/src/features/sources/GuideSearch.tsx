import { useState, type FormEvent } from 'react'
import { searchGuides, type SearchHit } from '../../api/sources'

/** Free-text search across the indexed guide texts (/api/search: BM25 + embeddings, fused by RRF). */
export default function GuideSearch() {
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<SearchHit[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const run = (e: FormEvent) => {
    e.preventDefault()
    if (!q.trim()) return
    setLoading(true); setError(null)
    searchGuides(q.trim()).then((r) => setHits(r.results))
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
      {error && <div className="alert bad" role="alert">{error}</div>}
      {hits && hits.length === 0 && <div className="muted">لا توجد نتائج.</div>}
      {hits && hits.length > 0 && (
        <ol className="search-hits">
          {hits.map((h) => (
            <li key={`${h.guide_id}:${h.page}:${h.snippet.slice(0, 20)}`}>
              <div className="hit-head">
                <b>{h.guide_name}</b>
                <span className="muted">{[h.clause, `ص${h.printed_page ?? h.page}`].filter(Boolean).join(' · ')}</span>
                {h.text_quality === 'garbled' && <span className="chip-flag">نص الصفحة مشوّه في الملف</span>}
              </div>
              <p className={h.text_quality === 'garbled' ? 'garbled' : ''}>{h.snippet}</p>
              {h.pdf_url && <a className="link" href={h.pdf_url} target="_blank" rel="noreferrer">افتح ص{h.printed_page ?? h.page} في الملف الرسمي ↗</a>}
            </li>
          ))}
        </ol>
      )}
      <div className="muted">النتائج نصوص الأدلة كما هي، مرتبة بالبحث النصي والدلالي معًا. التقرير استرشادي.</div>
    </section>
  )
}
