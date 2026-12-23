import { useEffect, useMemo, useState } from 'react'
import { analyzeParcel, type Finding, type Requirement } from '../api'
import { fmt, opWords, shortArticle } from '../features/agent/model'

/* «سجل التعارضات بين الأدلة»: built in the browser from the real analysis (/api/analyze) of the demo parcels,
   for each project type. Only metrics where two different guides speak are listed; the classification is
   the agent's own verdict. No endpoint lists cross-guide differences for the whole city yet, so this record
   covers what those parcels reach (both general and Wadi Hanifa guides). */

const PARCELS = ['P-001', 'P-002', 'P-003']
const TYPES: [string, string][] = [['residential', 'سكني'], ['commercial', 'تجاري'], ['mixed', 'مختلط']]
const DEFAULT_AUTHORITY = 'أمانة منطقة الرياض'

type Cls = 'ok' | 'warn' | 'ref'
const CLS: Record<Cls, string> = { ok: 'تُحل بالأشد', warn: 'تحتاج تفسير', ref: 'تعارض حقيقي محال' }

interface Diff {
  key: string
  label: string
  cls: Cls
  a: Requirement
  b: Requirement
  reason: string
  authority: string
  seen: Set<string>
}

const unitOf = (metric: string) => (metric === 'coverage_ratio' ? '٪' : metric === 'floors' ? 'دور'
  : metric === 'parking_spaces' ? 'موقف' : metric.startsWith('parking') ? 'موقف لكل وحدة' : metric.endsWith('_m2') ? 'م²' : metric.endsWith('_m') ? 'م' : '')

function classify(f: Finding): Cls | null {
  if (f.verdict === 'متعارض') return 'ref'
  if (f.verdict === 'يحتاج تفسير من الجهة المختصة') return 'warn'
  const values = new Set(f.requirements.map((r) => `${r.operator}${r.value}`))
  return values.size > 1 ? 'ok' : null
}

function pair(f: Finding): [Requirement, Requirement] {
  const reqs = f.requirements
  const lo = reqs.find((r) => r.operator === '>=' && r.value === f.allowed_min)
  const hi = reqs.find((r) => r.operator === '<=' && r.value === f.allowed_max)
  if (f.verdict === 'متعارض' && lo && hi && lo.citation.guide_id !== hi.citation.guide_id) return [lo, hi]
  const a = reqs[0]
  return [a, reqs.find((r) => r.citation.guide_id !== a.citation.guide_id) ?? reqs[1]]
}

export default function ConflictsPage() {
  const [diffs, setDiffs] = useState<Diff[] | null>(null)
  const [failed, setFailed] = useState(0)
  const [q, setQ] = useState('')
  const [only, setOnly] = useState<Cls | 'all'>('all')

  useEffect(() => {
    const jobs = PARCELS.flatMap((p) => TYPES.map(([t, tl]) => analyzeParcel({ parcel_id: p, project_type: t })
      .then((r) => ({ p, tl, r }))))
    Promise.allSettled(jobs).then((res) => {
      const by = new Map<string, Diff>()
      let bad = 0
      for (const x of res) {
        if (x.status === 'rejected') { bad++; continue }
        const { p, tl, r } = x.value
        for (const f of r.findings) {
          if (new Set(f.requirements.map((q) => q.citation.guide_id)).size < 2) continue
          const cls = classify(f)
          if (!cls) continue
          const [a, b] = pair(f)
          const key = [f.metric, cls, ...f.requirements.map((q) => `${q.citation.guide_id}${q.operator}${q.value}`).sort()].join('|')
          const d = by.get(key) ?? { key, label: f.label, cls, a, b, reason: f.reason,
            authority: f.requirements.find((q) => q.scope === 'special')?.issuing_authority ?? DEFAULT_AUTHORITY, seen: new Set<string>() }
          d.seen.add(`${p} (${tl})`)
          by.set(key, d)
        }
      }
      const order: Cls[] = ['ref', 'warn', 'ok']
      setDiffs([...by.values()].sort((x, y) => order.indexOf(x.cls) - order.indexOf(y.cls) || x.label.localeCompare(y.label, 'ar')))
      setFailed(bad)
    })
  }, [])

  const count = (c: Cls) => diffs?.filter((d) => d.cls === c).length ?? 0
  const shown = useMemo(() => (diffs ?? []).filter((d) => (only === 'all' || d.cls === only) &&
    (!q.trim() || [d.label, d.a.citation.guide_name, d.b.citation.guide_name, d.authority].join(' ').includes(q.trim()))), [diffs, q, only])

  const side = (r: Requirement, metric: string) => (
    <div>
      <b>{r.value == null ? 'بلا رقم محدد' : `${opWords(r.operator)} ${fmt(r.value)} ${unitOf(metric)}`}</b>
      <div className="o-muted o-small">{r.citation.short_name ?? r.citation.guide_name} · {shortArticle(r.citation.article)} · ص{r.citation.printed_page ?? r.citation.page}</div>
      {r.note && <div className="o-small">{r.note}</div>}
    </div>
  )

  return (
    <div className="o-page">
      <header className="o-top"><h1 className="o-crumb">سجل التعارضات بين الأدلة</h1></header>
      <div className="o-page-body">
        <div className="o-tiles4">
          <div><b>{diffs ? fmt(diffs.length) : '…'}</b><span>اختلافات مرصودة</span></div>
          <div className="ok"><b>{diffs ? fmt(count('ok')) : '…'}</b><span>تُحل بالأشد أو بالنسخة الأحدث</span></div>
          <div className="warn"><b>{diffs ? fmt(count('warn')) : '…'}</b><span>تحتاج تفسير</span></div>
          <div className="ref"><b>{diffs ? fmt(count('ref')) : '…'}</b><span>تعارض حقيقي محال</span></div>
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
          {!diffs ? <div className="o-muted o-pad">أقرأ الأدلة السارية على القطع التجريبية…</div> : shown.length === 0 ? (
            <div className="o-muted o-pad">لا توجد نتائج مطابقة.</div>
          ) : (
            <table className="o-tbl">
              <thead><tr><th>البند</th><th>الدليل الأول</th><th>الدليل الثاني</th><th>التصنيف</th><th>الجهة المختصة</th></tr></thead>
              <tbody>
                {shown.map((d) => (
                  <tr key={d.key}>
                    <td><b>{d.label}</b><div className="o-muted o-small" title={d.reason}>{[...d.seen].join('، ')}</div></td>
                    <td>{side(d.a, d.a.metric)}</td>
                    <td>{side(d.b, d.b.metric)}</td>
                    <td><span className={`o-chip ${d.cls}`}><i aria-hidden="true" />{CLS[d.cls]}</span></td>
                    <td>{d.authority}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <p className="o-muted o-small">المصدر: تحليل الوكيل للقطع التجريبية ({PARCELS.join('، ')}) لكل نوع مشروع، والتصنيف حكم الوكيل نفسه.
          الوكيل لا يحسم التعارض الحقيقي بل يحيله للجهة المختصة.{failed > 0 && ` تعذر ${fmt(failed)} من التحليلات.`}</p>
      </div>
    </div>
  )
}
