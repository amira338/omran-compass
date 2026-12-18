import { useState } from 'react'
import type { AnalyzeReport, Requirement, CheckResponse } from '../../api'
import SourceQuote from '../sources/SourceQuote'
import {
  UI_STATUS, countsOf, opWords, requiredText, shortArticle, withUnit,
  type Conflict, type Row, type UiStatus,
} from './model'

export function Chip({ status, children }: { status: UiStatus | 'plain'; children?: React.ReactNode }) {
  return <span className={`o-chip ${status}`}><i aria-hidden="true" />{children ?? (status === 'plain' ? '' : UI_STATUS[status])}</span>
}

const DocIcon = () => <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h9l4 4v14H6z" /></svg>

export function Cite({ text, href }: { text: string; href?: string | null }) {
  return href
    ? <a className="o-cite" href={href} target="_blank" rel="noreferrer"><DocIcon />{text}</a>
    : <span className="o-cite"><DocIcon />{text}</span>
}

interface Props {
  check: CheckResponse | null
  report: AnalyzeReport | null
  rows: Row[]
  conflicts: Conflict[]
  onEditProject: () => void
  /** «أهم الأرقام لقطعتك», built by the page (it holds the envelope) */
  keyNumbers?: React.ReactNode
  /** opens the prepared message for the competent authority */
  onContact: (about: Contact) => void
}

export type Contact = { conflict: Conflict } | { row: Row } | 'general'

export default function ResultsTab({ check, report, rows, conflicts, onEditProject, keyNumbers, onContact }: Props) {
  const c = countsOf(rows)
  const approx = report?.parcel?.approximate_zones ?? []
  return (
    <div className="o-results">
      {check ? (
        <div className="o-sum" role="status" aria-label="ملخص النتائج">
          {(['ok', 'bad', 'warn', 'ref'] as UiStatus[]).map((k) => (
            <div key={k} className={`o-s ${k}`}><b>{c[k].toLocaleString('ar-SA-u-nu-latn')}</b><span>{UI_STATUS[k]}</span></div>
          ))}
        </div>
      ) : (
        <div className="alert info o-mb">لم تُدخل بيانات مشروعك بعد، فهذه الأدلة والتعارضات فقط.
          {' '}<button type="button" className="o-linkbtn" onClick={onEditProject}>أدخل بيانات مشروعك</button> لأقارنه بالاشتراطات.</div>
      )}

      {keyNumbers}

      {conflicts.map((x) => <ConflictCard key={x.finding.metric} c={x} onContact={() => onContact({ conflict: x })} />)}

      {approx.length > 0 && (
        <div className="o-note warn">حدود {approx.join('، ')} في هذا العرض تقريبية وليست طبقة رسمية؛ تأكد من انطباق الدليل الخاص على القطعة من الجهة المختصة.</div>
      )}

      {rows.length > 0 && (
        <div className="o-rq-table" role="table" aria-label="الاشتراطات">
          <div className="o-rq o-rqh" role="row">
            <div role="columnheader">الاشتراط</div><div role="columnheader">مشروعك</div><div role="columnheader">المطلوب</div>
            <div role="columnheader">النتيجة</div><div role="columnheader">المصدر</div>
          </div>
          {rows.map((x) => <RequirementRow key={x.r.metric} x={x} onContact={x.status === 'warn' ? () => onContact({ row: x }) : undefined} />)}
        </div>
      )}
      {check && rows.length === 0 && <div className="o-muted">لا توجد اشتراطات موثقة تنطبق على هذا النوع من المشاريع في هذا الموقع بعد.</div>}
      {check && check.not_covered.length > 0 && (
        <p className="o-muted o-mt">لم تُفحص لعدم وجود اشتراط موثق في الأدلة السارية: {check.not_covered.map((m) => m.label).join('، ')}.</p>
      )}
      <div className="o-help-card-row">
        <div><b>المعلومات غير كافية؟</b>
          <p className="o-muted o-small">نجهز لك رسالة للجهة المختصة من نتائج هذا التحليل، وكل حكم فيها بمصدره. لا نحفظ شيئًا ولا نرسل شيئًا نيابة عنك.</p></div>
        <button type="button" className="o-btn ghost sm" onClick={() => onContact('general')}>تواصل مع مختص</button>
      </div>
      {check && check.notes.length > 0 && (
        <details className="why o-mt"><summary>ملاحظات الفحص ({check.notes.length})</summary>
          <ul>{check.notes.map((n, i) => <li key={i}>{n}</li>)}</ul></details>
      )}
    </div>
  )
}

function RequirementRow({ x, onContact }: { x: Row; onContact?: () => void }) {
  const { r, binding } = x
  const [open, setOpen] = useState(false)
  return (
    <div className={`o-rq-wrap ${open ? 'open' : ''}`} role="rowgroup">
      <div className="o-rq" role="row">
        <div className="c1" role="cell"><b>{r.label}</b><div className="o-muted o-small">{x.why}</div></div>
        <div className="c2" role="cell">{r.project_value == null ? <span className="o-muted">غير مدخلة</span> : withUnit(r.project_value, r.unit)}</div>
        <div className="c3" role="cell">{requiredText(r.operator, r.limit, r.unit)}</div>
        <div className="c4" role="cell"><Chip status={x.status} />
          {onContact && <button type="button" className="o-linkbtn o-small o-contact" onClick={onContact}>تواصل مع مختص</button>}</div>
        <div className="c5" role="cell">
          {x.cite && (
            <button type="button" className="o-cite as-btn" aria-expanded={open} onClick={() => setOpen(!open)}
              title="اعرض نص المادة كما ورد في الدليل"><DocIcon />{x.cite}</button>
          )}
        </div>
      </div>
      {open && binding && (
        <div className="o-rq-more">
          {r.explanation && <p className="o-explain">{r.explanation.text} <span className="o-muted">({r.explanation.source_ar})</span></p>}
          <SourceQuote guide={binding.guide_id} page={binding.page}
            query={[binding.note, r.label, binding.article].filter(Boolean).join(' ')} defaultOpen />
          <details className="why"><summary>لماذا هذه النتيجة؟</summary><p>{r.audit}</p></details>
        </div>
      )}
    </div>
  )
}

function Side({ r, unit }: { r: Requirement; unit: string }) {
  return (
    <div className="o-cmp-side">
      <div className="o-muted o-small">{r.citation.short_name ?? r.citation.guide_name}</div>
      <b>{opWords(r.operator)} {withUnit(r.value, unit)}</b>
      {r.note && <div className="o-small">{r.note}</div>}
      <Cite text={`${shortArticle(r.citation.article)} · ص${r.citation.printed_page ?? r.citation.page}`} />
    </div>
  )
}

function ConflictCard({ c, onContact }: { c: Conflict; onContact: () => void }) {
  return (
    <article className="o-conf" aria-label={`تعارض: ${c.finding.label}`}>
      <div className="o-conf-hd">
        <Chip status="ref">تعارض بين دليلين · أُحيل للجهة المختصة</Chip>
        <b>{c.finding.label}</b>
        <span className="o-muted o-small o-push">الوكيل لم يحسمه</span>
      </div>
      <div className="o-cmp">
        <Side r={c.a} unit={c.unit} />
        <div className="o-vs" aria-label="يختلف عن">≠</div>
        <Side r={c.b} unit={c.unit} />
      </div>
      <div className="o-conf-ft">
        <span className="o-muted o-small">
          {c.infeasible ? 'لا يمكن الالتزام بالاثنين معًا. ' : `${c.finding.reason} `}
          الجهة المختصة: <b className="o-ink">{c.authority}</b>
        </span>
        <button type="button" className="o-btn sm o-btn-ref o-push" onClick={onContact}>تواصل مع مختص</button>
      </div>
    </article>
  )
}
