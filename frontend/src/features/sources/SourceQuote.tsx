import { useEffect, useState } from 'react'
import { getQuote, type Quote } from '../../api/sources'
import { VersionBadge } from './GuideSearch'

interface Props {
  guide: string
  page: number
  /** words of the requirement, to pick the right passage on the page */
  query: string
  /** show the text right away (the reader already asked for it) */
  defaultOpen?: boolean
}

/** «نص المادة»: the guide's own text for a cited page, fetched when opened (the check stays fast). */
export default function SourceQuote({ guide, page, query, defaultOpen }: Props) {
  const [quote, setQuote] = useState<Quote | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const load = () => {
    if (quote || loading) return
    setLoading(true); setError(null)
    getQuote(guide, page, query).then(setQuote)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
      .finally(() => setLoading(false))
  }

  useEffect(() => { if (defaultOpen) load() }, [defaultOpen]) // eslint-disable-line react-hooks/exhaustive-deps

  if (defaultOpen) {
    return (
      <div className="quote">
        <div className="o-quote-title">نص المادة</div>
        {loading && <p className="muted">جاري جلب النص...</p>}
        {error && <p className="field-error">{error}</p>}
        {quote && <QuoteBody q={quote} askedPage={page} />}
      </div>
    )
  }
  return (
    <details className="why quote" onToggle={(e) => { if ((e.target as HTMLDetailsElement).open) load() }}>
      <summary>نص المادة</summary>
      {loading && <p className="muted">جاري جلب النص...</p>}
      {error && <p className="field-error">{error}</p>}
      {quote && <QuoteBody q={quote} askedPage={page} />}
    </details>
  )
}

export function QuoteBody({ q, askedPage }: { q: Quote; askedPage: number }) {
  const where = [q.guide_name, q.version && !q.guide_name.includes(q.version) ? `النسخة ${q.version}` : null,
    q.clause, `ص${q.printed_page ?? q.page}`].filter(Boolean).join(' · ')
  return (
    <div className="quote-body">
      <div className="quote-where">{where} <VersionBadge p={q} /></div>
      {q.method === 'search' && (
        <div className="alert warn-box">لا يوجد نص مفهرس في الصفحة {askedPage} نفسها (قد تكون صورة)، وهذا أقرب مقطع من الدليل نفسه في الصفحة {q.page}.</div>
      )}
      {q.text_quality === 'garbled' ? (
        <>
          <div className="alert warn-box">نص هذه الصفحة في ملف PDF مشوّه لأن خط الملف تالف، فلا يصلح للاقتباس. اقرأ المادة من الصفحة في الملف الرسمي.</div>
          <details className="raw">
            <summary>عرض النص المستخرج كما هو</summary>
            <blockquote className="garbled">{q.text}</blockquote>
          </details>
        </>
      ) : <blockquote>{q.text}</blockquote>}
      {q.pdf_url && <a className="link" href={q.pdf_url} target="_blank" rel="noreferrer">افتح ص{q.printed_page ?? q.page} في الملف الرسمي ↗</a>}
    </div>
  )
}
