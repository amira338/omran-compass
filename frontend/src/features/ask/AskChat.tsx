/**
 * «اسأل البوصلة»: the conversation, shared by the full page (AskPage) and the side panel (AskPanel).
 * The conversation lives in React memory only (no localStorage, no server copy): closing the page clears it.
 */
import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { askCompass, guideOptions, MAX_QUESTION, type GuideOption } from './api'
import type { AskCitation, AskConflict, AskContext, AskResponse, ChatTurn } from './types'

export const SUGGESTIONS = [
  'كم الارتداد الأمامي للعمارة السكنية؟',
  'كم موقف سيارة مطلوب لكل شقة؟',
  'ما نسبة البناء في الدور الأرضي للعمائر السكنية؟',
  'كم عدد الأدوار المسموح بها في وادي حنيفة؟',
  'كيف أحلل أرضي في المنصة؟',
]

export const DISCLAIMER = 'الإجابات استرشادية ومأخوذة من الأدلة الرسمية فقط، ولا تُحفظ المحادثة بعد إغلاقها.'

// ------------------------------------------------------------------ state

export function useAskChat() {
  const [turns, setTurns] = useState<ChatTurn[]>([])
  const [busy, setBusy] = useState(false)
  const next = useRef(1)
  const ctrl = useRef<AbortController | null>(null)

  useEffect(() => () => ctrl.current?.abort(), [])

  const send = useCallback(async (question: string, scope: string[] | null) => {
    const q = question.trim()
    if (!q || busy) return
    const previous = turns.filter((t) => t.role === 'user').map((t) => (t as { text: string }).text)
    setTurns((ts) => [...ts, { id: next.current++, role: 'user', text: q }])
    setBusy(true)
    ctrl.current = new AbortController()
    try {
      const answer = await askCompass(q, scope, previous, ctrl.current.signal)
      setTurns((ts) => [...ts, { id: next.current++, role: 'assistant', answer }])
    } catch (e) {
      if ((e as Error).name === 'AbortError') return
      setTurns((ts) => [...ts, { id: next.current++, role: 'error', text: (e as Error).message, question: q }])
    } finally {
      setBusy(false)
    }
  }, [busy, turns])

  const clear = useCallback(() => { ctrl.current?.abort(); setTurns([]); setBusy(false) }, [])
  return { turns, busy, send, clear }
}

// ------------------------------------------------------------------ small pieces

const btnReset = 'font-[inherit] cursor-pointer border-0 bg-transparent p-0'

function citationLabel(c: { guide_title: string; clause: string | null; page: number | null; printed_page: number | null }) {
  const page = c.printed_page ?? c.page
  return [c.guide_title, c.clause, page ? `ص${page}` : null].filter(Boolean).join(' · ')
}

function guideHref(id: string, page: number | null) {
  return `/guides/${encodeURIComponent(id)}${page ? `?page=${page}` : ''}`
}

function CitationChip({ c, n, active }: { c: AskCitation; n: number; active: boolean }) {
  return (
    <Link
      to={guideHref(c.guide_id, c.page)}
      id={undefined}
      title={c.quote}
      className={`inline-flex max-w-full items-center gap-1.5 rounded-full border px-2.5 py-1 text-[.78rem] no-underline transition-colors
        border-[color:var(--line)] bg-[var(--surface-2)] text-[color:var(--ink-2)] hover:border-[color:var(--primary)] hover:text-[color:var(--primary)]
        ${active ? 'ring-2 ring-[color:var(--hl-strong)]' : ''}`}
    >
      <span className="grid h-[18px] min-w-[18px] place-items-center rounded-full bg-[var(--primary-soft)] px-1 text-[.7rem] font-semibold text-[color:var(--primary)]">{n}</span>
      <span className="truncate">{citationLabel(c)}</span>
      {c.kind === 'table' && <span className="shrink-0 text-[.68rem] text-[color:var(--ok)]">موثّق</span>}
    </Link>
  )
}

/** The answer text: paragraphs, «> » quotes of the guides' own text, and [n] markers that point at chip n. */
function AnswerText({ md, onMarker }: { md: string; onMarker: (n: number) => void }) {
  const inline = (text: string): ReactNode[] =>
    text.split(/(\[\d+\])/g).filter(Boolean).map((part, i) => {
      const m = /^\[(\d+)\]$/.exec(part)
      if (!m) return <Fragment key={i}>{part}</Fragment>
      const n = Number(m[1])
      return (
        <button key={i} type="button" onClick={() => onMarker(n)} aria-label={`المصدر ${n}`}
          className={`${btnReset} mx-0.5 align-super text-[.68rem] font-semibold text-[color:var(--primary)] hover:underline`}>
          [{n}]
        </button>
      )
    })
  return (
    <div className="space-y-2.5 text-[.95rem] leading-[1.85] text-[color:var(--ink)]">
      {md.split(/\n{2,}/).map((block, i) =>
        block.startsWith('> ') ? (
          <blockquote key={i} className="m-0 border-s-[3px] border-[color:var(--primary)] bg-[var(--surface-2)] px-3 py-2 text-[.9rem] text-[color:var(--ink-2)] rounded-e-md">
            {inline(block.replace(/^> /gm, ''))}
          </blockquote>
        ) : (
          <p key={i} className="m-0">{inline(block)}</p>
        ),
      )}
    </div>
  )
}

function ConflictBox({ c }: { c: AskConflict }) {
  return (
    <section className="rounded-[var(--radius)] border border-[color:var(--ref)]/40 bg-[var(--ref-soft)] p-3" aria-label={`اختلاف بين الأدلة: ${c.topic}`}>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h4 className="m-0 text-[.9rem] font-semibold text-[color:var(--ref)]">اختلاف بين الأدلة: {c.topic}</h4>
        <span className="rounded-full bg-[var(--ref)] px-2.5 py-0.5 text-[.72rem] font-semibold text-[color:var(--surface)]">{c.status}</span>
      </div>
      <div className="grid gap-2 [grid-template-columns:repeat(auto-fit,minmax(170px,1fr))]">
        {c.items.map((it, i) => (
          <div key={i} className="flex flex-col gap-1 rounded-md border border-[color:var(--line)] bg-[var(--surface)] p-2.5">
            <div className="flex items-start justify-between gap-2">
              <span className="text-[.78rem] font-semibold text-[color:var(--ink-2)]">{it.guide_title}</span>
              <span className="shrink-0 rounded bg-[var(--surface-2)] px-1.5 text-[.66rem] text-[color:var(--ink-3)]">
                {it.scope === 'special' ? 'كود خاص' : 'دليل عام'}
              </span>
            </div>
            <div className="text-[1.05rem] font-bold text-[color:var(--ink)]">{it.value}</div>
            {it.note && it.note !== it.value && <div className="text-[.74rem] leading-snug text-[color:var(--ink-3)]">{it.note}</div>}
            <Link to={guideHref(it.guide_id, it.page)} className="mt-auto text-[.72rem] text-[color:var(--primary)] no-underline hover:underline">
              {[it.clause, it.printed_page ?? it.page ? `ص${it.printed_page ?? it.page}` : null].filter(Boolean).join(' · ')}
            </Link>
          </div>
        ))}
      </div>
      <p className="m-0 mt-2 text-[.78rem] text-[color:var(--ink-2)]">
        {c.note}{c.authorities.length ? ` الجهات المصدرة: ${c.authorities.join('، ')}.` : ''}
      </p>
    </section>
  )
}

const SOURCE_LABEL: Record<string, string> = {
  llm: 'صياغة آلية من نصوص الأدلة، متحقق منها',
  extractive: 'نصوص الأدلة كما وردت',
  faq: 'من دليل استخدام المنصة',
}

function AuditLine({ a }: { a: AskResponse }) {
  const t = a.trail
  if (!t.guides_searched) return null
  const parts = [`بحثت في ${t.guides_searched} دليلاً`, `وجدت ${t.passages_found} مواد`]
  if (t.latest_version_checked) parts.push('تحققت من آخر نسخة معتمدة')
  return (
    <details className="group text-[.74rem] text-[color:var(--ink-3)]">
      <summary className="cursor-pointer list-none select-none hover:text-[color:var(--ink-2)]">
        <span aria-hidden="true">✓ </span>{parts.join(' · ')}
        <span className="ms-1 underline decoration-dotted group-open:hidden">سجل التدقيق</span>
      </summary>
      <ol className="m-0 mt-1.5 space-y-0.5 ps-5">
        {t.steps.map((s, i) => <li key={i}>{s}</li>)}
      </ol>
    </details>
  )
}

function AnswerCard({ a }: { a: AskResponse }) {
  const [active, setActive] = useState<number | null>(null)
  const timer = useRef<number>()
  const flash = (n: number) => {
    setActive(n)
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setActive(null), 1600)
  }
  useEffect(() => () => window.clearTimeout(timer.current), [])

  if (a.status !== 'answered') {
    const notFound = a.status === 'not_found'
    return (
      <div className={`rounded-[var(--radius)] border p-3 text-[.9rem] leading-relaxed
        ${notFound ? 'border-[color:var(--warn)]/30 bg-[var(--warn-soft)] text-[color:var(--ink)]' : 'border-[color:var(--line)] bg-[var(--surface-2)] text-[color:var(--ink-2)]'}`}>
        {a.answer_md}
        <div className="mt-1.5"><AuditLine a={a} /></div>
      </div>
    )
  }
  return (
    <div className="space-y-3 rounded-[var(--radius)] border border-[color:var(--line)] bg-[var(--surface)] p-3.5 shadow-[var(--shadow)]">
      <AuditLine a={a} />
      <AnswerText md={a.answer_md} onMarker={flash} />
      {a.conflicts.map((c) => <ConflictBox key={c.metric} c={c} />)}
      {a.citations.length > 0 && (
        <div>
          <div className="mb-1.5 text-[.72rem] font-semibold text-[color:var(--ink-3)]">المصادر</div>
          <div className="flex flex-wrap gap-1.5">
            {a.citations.map((c, i) => <CitationChip key={i} c={c} n={i + 1} active={active === i + 1} />)}
          </div>
          {a.citations.some((c) => c.superseded) && (
            <p className="m-0 mt-1.5 text-[.72rem] text-[color:var(--ink-3)]">بعض المصادر نسخة سابقة ما زالت معتمدة، لأن النسخة الأحدث لم تُوثق بعد.</p>
          )}
        </div>
      )}
      {SOURCE_LABEL[a.source] && <div className="text-[.7rem] text-[color:var(--ink-3)]">{SOURCE_LABEL[a.source]}</div>}
    </div>
  )
}

// ------------------------------------------------------------------ the conversation

export function Messages({ turns, busy, onRetry, compact }: {
  turns: ChatTurn[]; busy: boolean; onRetry: (q: string) => void; compact?: boolean
}) {
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [turns.length, busy])
  return (
    <div className={`flex flex-col ${compact ? 'gap-3' : 'gap-4'}`} aria-live="polite">
      {turns.map((t) =>
        t.role === 'user' ? (
          <div key={t.id} className="flex justify-start">
            <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-ss-sm bg-[var(--primary)] px-3.5 py-2 text-[.92rem] text-[color:var(--primary-ink)]">
              {t.text}
            </div>
          </div>
        ) : t.role === 'assistant' ? (
          <div key={t.id} className="max-w-full"><AnswerCard a={t.answer} /></div>
        ) : (
          <div key={t.id} className="rounded-[var(--radius)] border border-[color:var(--bad)]/30 bg-[var(--bad-soft)] p-3 text-[.86rem] text-[color:var(--ink)]">
            {t.text}
            <button type="button" onClick={() => onRetry(t.question)}
              className={`${btnReset} ms-2 text-[color:var(--primary)] underline`}>إعادة المحاولة</button>
          </div>
        ),
      )}
      {busy && (
        <div className="flex items-center gap-2 text-[.85rem] text-[color:var(--ink-3)]" role="status">
          <span className="inline-flex gap-1" aria-hidden="true">
            {[0, 1, 2].map((i) => (
              <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-[var(--primary)]" style={{ animationDelay: `${i * 120}ms` }} />
            ))}
          </span>
          أبحث في الأدلة…
        </div>
      )}
      <div ref={end} />
    </div>
  )
}

export function Suggestions({ onPick, items = SUGGESTIONS }: { onPick: (q: string) => void; items?: string[] }) {
  return (
    <div className="flex flex-wrap gap-2">
      {items.map((s) => (
        <button key={s} type="button" onClick={() => onPick(s)}
          className="font-[inherit] cursor-pointer rounded-full border border-[color:var(--line)] bg-[var(--surface)] px-3 py-1.5 text-[.82rem] text-[color:var(--ink-2)] transition-colors hover:border-[color:var(--primary)] hover:bg-[var(--primary-soft)] hover:text-[color:var(--primary)]">
          {s}
        </button>
      ))}
    </div>
  )
}

const ALL = '__all__'
const CONTEXT = '__context__'

/** The text box, the send button and the scope menu (all guides / the context's guides / one guide). */
export function Composer({ onSend, busy, context, autoFocus }: {
  onSend: (q: string, scope: string[] | null) => void; busy: boolean; context?: AskContext | null; autoFocus?: boolean
}) {
  const [text, setText] = useState('')
  const [scope, setScope] = useState<string>(context?.guideIds.length ? CONTEXT : ALL)
  const [guides, setGuides] = useState<GuideOption[]>([])
  const box = useRef<HTMLTextAreaElement>(null)

  useEffect(() => { guideOptions().then(setGuides).catch(() => setGuides([])) }, [])
  useEffect(() => { setScope(context?.guideIds.length ? CONTEXT : ALL) }, [context?.label, context?.guideIds.join(',')]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (autoFocus) box.current?.focus() }, [autoFocus])

  const scopeIds = useMemo(() => (scope === ALL ? null : scope === CONTEXT ? context?.guideIds ?? null : [scope]),
    [scope, context])
  const submit = () => {
    if (!text.trim() || busy) return
    onSend(text, scopeIds)
    setText('')
  }
  const left = MAX_QUESTION - text.length

  return (
    <form onSubmit={(e) => { e.preventDefault(); submit() }}
      className="rounded-2xl border border-[color:var(--line)] bg-[var(--surface)] p-2 shadow-[var(--shadow)] focus-within:border-[color:var(--primary)]">
      <label className="sr-only" htmlFor="ask-q">سؤالك</label>
      <textarea id="ask-q" ref={box} rows={2} maxLength={MAX_QUESTION} value={text}
        placeholder="اكتب سؤالك عن الأدلة والاشتراطات العمرانية…"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit() } }}
        className="block w-full resize-none border-0 bg-transparent px-2 py-1.5 font-[inherit] text-[.95rem] leading-relaxed text-[color:var(--ink)] outline-none placeholder:text-[color:var(--ink-3)]" />
      <div className="flex items-center gap-2 px-1 pt-1">
        <label className="sr-only" htmlFor="ask-scope">نطاق البحث</label>
        <select id="ask-scope" value={scope} onChange={(e) => setScope(e.target.value)}
          className="min-w-0 max-w-[60%] flex-1 cursor-pointer truncate rounded-lg border border-[color:var(--line)] bg-[var(--surface-2)] px-2 py-1 font-[inherit] text-[.78rem] text-[color:var(--ink-2)]">
          <option value={ALL}>كل الأدلة (آخر نسخة)</option>
          {context?.guideIds.length ? <option value={CONTEXT}>{context.label}</option> : null}
          {guides.length > 0 && (
            <optgroup label="دليل واحد">
              {guides.map((g) => <option key={g.id} value={g.id}>{g.title}</option>)}
            </optgroup>
          )}
        </select>
        <span className={`ms-auto text-[.7rem] ${left < 50 ? 'text-[color:var(--warn)]' : 'text-[color:var(--ink-3)]'}`}>{left}</span>
        <button type="submit" disabled={busy || !text.trim()} aria-label="إرسال"
          className="grid h-9 w-9 cursor-pointer place-items-center rounded-full border-0 bg-[var(--primary)] text-[color:var(--primary-ink)] transition-opacity disabled:cursor-not-allowed disabled:opacity-40">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M19 12H5M11 6l-6 6 6 6" />
          </svg>
        </button>
      </div>
    </form>
  )
}
