import { Fragment, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getConflicts, type ConflictRegister, type RegisterLimit, type RegisterRow, type RegisterSide } from '../api'
import { fmt, opWords, shortArticle } from '../features/agent/model'

/* «سجل التعارضات بين الأدلة»: GET /api/conflicts compares every general guide that has checked numbers with every
   area code, and classifies each difference with the agent's own rules. Next to a conflict stand both sides' own
   words on precedence: shown, never applied. */

type Cls = RegisterRow['cls']
const CLS: Record<Cls, string> = { ref: 'تعارض حقيقي محال', warn: 'تحتاج تفسير', ok: 'تُحل بالأشد' }

const pageLink = (id: string, page: number) => `/guides/${encodeURIComponent(id)}?page=${page}`
const amount = (v: number, unit: string) => (unit === '%' ? `${fmt(v)}٪` : unit === 'دور' && v === 2 ? 'دورين'
  : unit === 'دور' && v >= 3 && v <= 10 ? `${fmt(v)} أدوار` : unit === 'دور' ? `${fmt(v)} دورًا` : `${fmt(v)} ${unit}`)
const valueText = (l: RegisterLimit, unit: string) => `${opWords(l.operator)} ${amount(l.value, unit)}`

/** One guide's records hold together: its lowest maximum and its highest minimum are what it asks for. */
const strictest = (limits: RegisterLimit[]) => ['<=', '>=', '='].flatMap((op) => {
  const same = limits.filter((l) => l.operator === op).sort((a, b) => (op === '<=' ? a.value - b.value : b.value - a.value))
  return same.slice(0, 1)
})

/** The limits of one or more guides that say the same thing, each guide linked to its page. The guide's notes show
 *  when the row is open. */
function Side({ sides, unit, open }: { sides: RegisterSide[]; unit: string; open: boolean }) {
  const { limits } = sides[0]
  const notes = [...new Set(limits.flatMap((l) => [l.note, l.exception]).filter(Boolean))]
  return (
    <div className="cf-side">
      <b>{strictest(limits).map((l) => valueText(l, unit)).join('، و')}</b>
      {sides.map((s) => (
        <div key={s.guide_id} className="o-small o-muted">
          {s.name} · {[...new Map(s.limits.map((l) => [l.page, l])).values()].map((l, i) => (
            <Fragment key={l.page}>{i > 0 && '، '}
              <Link className="link" to={pageLink(s.guide_id, l.page)} title={l.article}>{shortArticle(l.article)} ص{l.printed_page ?? l.page}</Link>
            </Fragment>))}
        </div>
      ))}
      {open && notes.map((n) => <div key={n} className="o-small">{n}</div>)}
    </div>
  )
}

/** Area codes with the same numbers and notes are shown together. */
function sameLimits(areas: RegisterSide[]): RegisterSide[][] {
  const by = new Map<string, RegisterSide[]>()
  for (const a of areas) {
    const key = a.limits.map((l) => `${l.operator}${l.value}${l.note}${l.exception}`).join('|')
    by.set(key, [...(by.get(key) ?? []), a])
  }
  return [...by.values()]
}

function Clauses({ row, clauses }: { row: RegisterRow; clauses: ConflictRegister['clauses'] }) {
  const area = row.areas.find((a) => clauses[a.guide_id])
  const own = area && clauses[area.guide_id]
  const general = clauses[row.general.guide_id]
  if (!area || !own) return null
  const quote = (title: string, id: string, c: NonNullable<typeof own>) => (
    <figure>
      <figcaption>{title}</figcaption>
      <blockquote>«{c.text}»</blockquote>
      <Link className="link o-small" to={pageLink(id, c.page)}>{c.article}، ص{c.printed_page ?? c.page}</Link>
    </figure>
  )
  return (
    <div className="cf-clauses">
      {quote(`كود ${row.program} يقول`, area.guide_id, own)}
      {general && quote(`${row.general.name} يقول`, row.general.guide_id, general)}
      <p><b>لماذا لا يحسمه الوكيل؟</b> البند يلغي الضوابط «السابقة» فقط
        {own.date_stated ? '،' : '، والكود لا يذكر تاريخ سريانه،'} ويؤكد في الوقت نفسه الالتزام بالاشتراطات البلدية. القرار عند {row.authority}.</p>
    </div>
  )
}

export default function ConflictsPage() {
  const [reg, setReg] = useState<ConflictRegister | null>(null)
  const [failed, setFailed] = useState(false)
  const [q, setQ] = useState('')
  const [only, setOnly] = useState<Cls | 'all'>('all')
  const [open, setOpen] = useState<Set<RegisterRow>>(new Set())

  useEffect(() => {
    getConflicts().then((r) => { setReg(r); setOpen(new Set(r.rows.filter((x) => x.cls === 'ref').slice(0, 1))) }).catch(() => setFailed(true))
  }, [])

  const shown = useMemo(() => (reg?.rows ?? []).filter((r) => (only === 'all' || r.cls === only) &&
    (!q.trim() || [r.label, r.program, r.authority, r.general.name, ...r.uses, ...r.areas.map((a) => a.name)].join(' ').includes(q.trim()))), [reg, q, only])

  const n = (c: Cls) => (reg ? fmt(reg.counts[c]) : '…')
  const toggle = (r: RegisterRow) => setOpen((s) => { const t = new Set(s); if (!t.delete(r)) t.add(r); return t })

  return (
    <div className="o-page">
      <header className="o-top"><h1 className="o-crumb">سجل التعارضات بين الأدلة</h1></header>
      <div className="o-page-body">
        <div className="o-tiles4">
          <div><b>{reg ? fmt(reg.rows.length) : '…'}</b><span>اختلافات مرصودة</span></div>
          <div className="ref"><b>{n('ref')}</b><span>تعارض حقيقي محال</span></div>
          <div className="warn"><b>{n('warn')}</b><span>تحتاج تفسير</span></div>
          <div className="ok"><b>{n('ok')}</b><span>تُحل بالأشد</span></div>
        </div>

        <section className="o-card o-tbl-card">
          <div className="o-tbl-tools">
            <form className="o-search" role="search" onSubmit={(e) => e.preventDefault()}>
              <span aria-hidden="true">⌕</span>
              <input placeholder="ابحث باسم البند أو الدليل أو الجهة" value={q} onChange={(e) => setQ(e.target.value)} aria-label="بحث" />
            </form>
            <div className="o-filters" role="group" aria-label="التصنيف">
              {(['all', 'ref', 'warn', 'ok'] as const).map((c) => (
                <button key={c} type="button" className={only === c ? 'on' : ''} aria-pressed={only === c} onClick={() => setOnly(c)}>
                  {c === 'all' ? 'الكل' : CLS[c]}</button>
              ))}
            </div>
          </div>
          {failed ? <div className="o-muted o-pad">تعذر تحميل السجل. حدّث الصفحة بعد قليل.</div>
            : !reg ? <div className="o-muted o-pad">أقارن الأدلة…</div>
              : shown.length === 0 ? <div className="o-muted o-pad">لا توجد نتائج مطابقة.</div> : (
                <table className="o-tbl">
                  <thead><tr><th>البند</th><th>الدليل العام</th><th>كود المنطقة</th><th>التصنيف</th><th>الجهة المختصة</th></tr></thead>
                  <tbody>
                    {shown.map((r) => (
                      <Fragment key={`${reg.rows.indexOf(r)}`}>
                        <tr className={open.has(r) ? 'open' : ''}>
                          <td><b>{r.label}</b>
                            <div className="o-small">{r.uses.join('، ')}</div>
                            {r.needs && <div className="o-muted o-small">الحالة: {r.needs}</div>}</td>
                          <td><Side sides={[r.general]} unit={r.unit} open={open.has(r)} /></td>
                          <td>{sameLimits(r.areas).map((s) => <Side key={s[0].guide_id} sides={s} unit={r.unit} open={open.has(r)} />)}</td>
                          <td><span className={`o-chip ${r.cls}`} title={r.reason}><i aria-hidden="true" />{CLS[r.cls]}</span>
                            {r.cls !== 'ok' && <button type="button" className="link cf-more" aria-expanded={open.has(r)} onClick={() => toggle(r)}>
                              {open.has(r) ? 'إخفاء التفاصيل' : 'أي الدليلين يسري؟'}</button>}</td>
                          <td>{r.authority}</td>
                        </tr>
                        {open.has(r) && <tr className="o-tbl-more"><td colSpan={5}><Clauses row={r} clauses={reg.clauses} /></td></tr>}
                      </Fragment>
                    ))}
                  </tbody>
                </table>
              )}
        </section>
        {reg && <p className="o-muted o-small">قرأ الوكيل {fmt(reg.guides_read)} دليلًا ساريًا له أرقام موثقة، ووجد في {fmt(reg.guides_compared)} منها
          حدودًا مشتركة تُقارن. المقارنة لاشتراطات المبنى وعلى الاستخدامات التي يسميها كود المنطقة، ولا تشمل إجمالي المواقف ومساحة الأرض والبنود التي ليس لها رقم واحد.
          الوكيل لا يحسم التعارض بل يحيله للجهة المختصة.</p>}
      </div>
    </div>
  )
}
