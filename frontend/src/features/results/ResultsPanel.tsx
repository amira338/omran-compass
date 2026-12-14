import type { CheckRequest, CheckResult, CheckSource, CheckStatus } from '../../api/check'
import { keyOf, type ComplianceState } from './useCompliance'
import { STATUS, StatusChip } from './status'
import SourceQuote from '../sources/SourceQuote'

const ORDER: CheckStatus[] = ['conflict', 'uncertain', 'compliant']
const DISCLAIMER = 'تقرير استرشادي وليس قرارًا رسميًا. لا يحسم التعارض بين الأدلة بل يحيله للجهة المختصة، ولا تُحفظ أي بيانات.'

const fmt = (n: number) => n.toLocaleString('ar-SA-u-nu-latn', { maximumFractionDigits: 2 })
const withUnit = (n: number, unit: string) => `${fmt(n)}${unit ? ` ${unit}` : ''}`
const limitWords = (op: string | null, v: number, unit: string) =>
  `${op === '<=' ? 'لا يزيد على' : op === '>=' ? 'لا يقل عن' : 'يساوي'} ${withUnit(v, unit)}`

interface Props {
  state: ComplianceState
  /** The request built from the current inputs; null while something is missing. */
  request: CheckRequest | null
  /** Why the check cannot run yet, in Arabic. */
  blockedReason?: string | null
}

export default function ResultsPanel({ state, request, blockedReason }: Props) {
  const { result, error, loading, run, checkedKey } = state
  const stale = !!result && !!request && keyOf(request) !== checkedKey
  const ordered = result ? [...result.results].sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status)) : []

  return (
    <section className="card stack results" aria-labelledby="res-title">
      <div className="card-title" id="res-title">٤. فحص المشروع مقابل الأدلة</div>
      <button type="button" className="btn block" disabled={!request || loading} onClick={() => request && run(request)}>
        {loading ? 'جاري الفحص...' : result ? 'أعد الفحص' : 'افحص المشروع'}
      </button>
      {!request && blockedReason && <div className="muted">{blockedReason}</div>}
      {stale && <div className="alert info">تغيّرت بيانات القطعة أو المشروع بعد آخر فحص. اضغط «أعد الفحص» لتحديث النتائج.</div>}
      {error && <div className="alert bad" role="alert">{error}</div>}

      {result && (
        <>
          <div className="tiles" role="status" aria-label="ملخص النتائج">
            {(['compliant', 'conflict', 'uncertain'] as const).map((k) => (
              <div key={k} className={`tile ${STATUS[k].cls}`}>
                <b>{result.summary[k]}</b>
                <span><span aria-hidden="true">{STATUS[k].icon} </span>{STATUS[k].label}</span>
              </div>
            ))}
          </div>

          {ordered.length === 0 && (
            <div className="muted">لا توجد اشتراطات موثقة تنطبق على هذا النوع من المشاريع في هذا الموقع بعد.</div>
          )}
          <div className={`check-list ${stale ? 'is-stale' : ''}`}>
            {ordered.map((r) => <CheckCard key={r.metric} r={r} />)}
          </div>

          {result.not_covered.length > 0 && (
            <div className="muted">
              لم تُفحص لعدم وجود اشتراط موثق في الأدلة السارية: {result.not_covered.map((m) => m.label).join('، ')}.
            </div>
          )}
          {result.notes.length > 0 && (
            <details className="why">
              <summary>ملاحظات الفحص ({result.notes.length})</summary>
              <ul>{result.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
            </details>
          )}
        </>
      )}
      <div className="alert warn-box disclaimer">{result?.disclaimer ?? DISCLAIMER}</div>
    </section>
  )
}

function CheckCard({ r }: { r: CheckResult }) {
  const s = STATUS[r.status]
  return (
    <article className={`check-card ${s.cls}`} aria-label={`${r.label}: ${s.label}`}>
      <header className="check-head">
        <b>{r.label}</b>
        <StatusChip status={r.status} />
      </header>
      <div className="check-values">
        <div><span className="muted">قيمة مشروعك</span>
          <b className="num">{r.project_value === null ? 'غير مدخلة' : withUnit(r.project_value, r.unit)}</b></div>
        <div><span className="muted">الحد الأشد</span>
          <b className="num">{r.limit === null ? 'مشروط' : limitWords(r.operator, r.limit, r.unit)}</b></div>
      </div>
      {r.margin !== null && (
        <div className={`margin ${r.margin < 0 ? 'neg' : ''}`}>
          {r.margin < 0 ? `تجاوز الحد بـ ${withUnit(-r.margin, r.unit)}` : `هامش متبقٍ ${withUnit(r.margin, r.unit)}`}
        </div>
      )}
      <div className="chips">{r.sources.map((src, i) => <SourceChip key={i} src={src} unit={r.unit} />)}</div>
      {r.explanation && (
        <div className="explain">
          <p>{r.explanation.text}</p>
          <span className={`explain-src ${r.explanation.source}`}
            title={r.explanation.source === 'llm' ? 'صاغه الذكاء الاصطناعي من نتيجة الفحص ونص المادة، وفُحص أنه لا يغيّر الحكم ولا يضيف أرقامًا' : 'جمل ثابتة مبنية من نتيجة الفحص'}>
            {r.explanation.source_ar}</span>
        </div>
      )}
      <details className="why">
        <summary>لماذا؟</summary>
        <p>{r.audit}</p>
      </details>
      {uniquePages(r.sources).map((src) => (
        <div key={`${src.guide_id}:${src.page}`} className="quote-wrap">
          {r.sources.length > 1 && <span className="muted quote-of">{src.guide_name}</span>}
          <SourceQuote guide={src.guide_id} page={src.page} query={[src.note, r.label, src.article].filter(Boolean).join(' ')} />
        </div>
      ))}
    </article>
  )
}

function SourceChip({ src, unit }: { src: CheckSource; unit: string }) {
  const page = src.printed_page ?? src.page
  const version = src.version && !src.guide_name.includes(src.version) ? ` · النسخة ${src.version}` : ''
  const text = `${src.guide_name}${version} · ${src.article} · ص${page}`
  const mark = src.passes === true ? '✓' : src.passes === false ? '✕' : '؟'
  const value = src.value === null ? 'قيمة مشروطة' : limitWords(src.operator, src.value, unit)
  const title = [value, src.note, src.applicability_note && `قد لا ينطبق: ${src.applicability_note}`].filter(Boolean).join(' — ')
  const body = (
    <>
      <span className={`chip-mark ${src.passes === true ? 'ok' : src.passes === false ? 'bad' : 'warn'}`} aria-hidden="true">{mark}</span>
      <span className="chip-body">
        <span className="chip-text">{text}{src.url && <span aria-hidden="true"> ↗</span>}</span>
        <span className="chip-meta">
          <span className="chip-val">{value}</span>
          {!src.applies_certainly && <span className="chip-flag">قد لا ينطبق</span>}
        </span>
      </span>
    </>
  )
  return src.url
    ? <a className="src-chip" href={src.url} target="_blank" rel="noreferrer" title={title}>{body}</a>
    : <span className="src-chip" title={title}>{body}</span>
}

/** one quote per guide page (two records of one guide often sit on the same page) */
function uniquePages(sources: CheckSource[]): CheckSource[] {
  const seen = new Set<string>()
  return sources.filter((s) => { const k = `${s.guide_id}:${s.page}`; return seen.has(k) ? false : (seen.add(k), true) })
}
