import { useEffect, useMemo, useState } from 'react'
import { addGuide, listGuides } from '../api/client'
import { Field, PROJECT_TYPES, typeLabel } from '../components/ui'

const EMPTY = { guide_id: '', name: '', version: '', effective_date: '', supersedes: '',
  issuing_authority: '', scope: 'general', applies_to: ['residential'] }

// Sections in display order; anything else falls under its own authority name
const AUTHORITY_ORDER = ['الهيئة الملكية لمدينة الرياض', 'وزارة البلديات والإسكان', 'مؤسسة المسار الرياضي']

// A program groups related codes inside one authority
function programOf(g) {
  const id = g.guide_id
  if (/^RCRC-(WH-)?T\d/.test(id)) return 'الكود العمراني لمنطقة وادي حنيفة'
  if (id.startsWith('RCRC-RUC')) return 'كود الرياض العمراني (برنامج التوازن العقاري)'
  if (id.startsWith('RCRC-')) return 'أدلة أخرى'
  return null
}

// Versions of one guide share a lineage key (e.g. Wadi Hanifa T5.2 v1.0, v2.0, v2.3)
function lineageOf(g) {
  const t = g.guide_id.match(/^RCRC-(?:WH-)?(T\d\.\d)/)
  if (t) return `WH-${t[1]}`
  if (g.guide_id.startsWith('MOMAH-RES')) return 'MOMAH-RES'
  return g.guide_id
}

const versionNum = (g) => parseFloat((g.version.match(/\d+(\.\d+)?/) || ['0'])[0])
const yearOf = (g) => g.effective_date?.slice(0, 4) ?? (g.version.match(/(19|20)\d\d/) || [])[0]

const FILTERS = [['all', 'الكل'], ['active', 'جاهز'], ['collected', 'قيد الإعداد']]

export default function GuidesPage() {
  const [guides, setGuides] = useState([])
  const [form, setForm] = useState(EMPTY)
  const [showForm, setShowForm] = useState(false)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [open, setOpen] = useState(() => new Set())
  const toggleOpen = (id) => setOpen((o) => { const n = new Set(o); n.has(id) ? n.delete(id) : n.add(id); return n })
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState(null)
  const load = () => listGuides().then(setGuides).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const toggleType = (t) => setForm({ ...form, applies_to: form.applies_to.includes(t)
    ? form.applies_to.filter((x) => x !== t) : [...form.applies_to, t] })

  const isVerified = (g) => (g.status ?? 'verified') === 'verified'
  const superseded = useMemo(() => new Set(guides.filter(isVerified).map((g) => g.supersedes).filter(Boolean)), [guides])
  const stateOf = (g) => g.status === 'collected' ? 'collected' : g.status === 'unavailable' ? 'unavailable'
    : superseded.has(g.guide_id) ? 'superseded' : 'active'
  // a guide line is shown by its newest version, so filters and counts go by lineage
  const shown = guides.filter((g) => g.status !== 'unavailable')

  const lineState = (vs) => vs.some((g) => stateOf(g) === 'active') ? 'active' : 'collected'

  // authority -> program -> lineage -> versions (newest first)
  const sections = useMemo(() => {
    const q = query.trim()
    const keep = shown.filter((g) => !q || `${g.name} ${g.short_name ?? ''} ${g.guide_id}`.includes(q))
    const byAuth = new Map()
    for (const g of keep) {
      const auth = g.issuing_authority
      if (!byAuth.has(auth)) byAuth.set(auth, new Map())
      const prog = programOf(g) ?? ''
      const progs = byAuth.get(auth)
      if (!progs.has(prog)) progs.set(prog, new Map())
      const lin = progs.get(prog)
      const key = lineageOf(g)
      lin.set(key, [...(lin.get(key) ?? []), g])
    }
    const rank = (a) => (AUTHORITY_ORDER.indexOf(a) + 1 || 99)
    return [...byAuth.entries()].sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b, 'ar')).map(([auth, progs]) => ({
      auth,
      programs: [...progs.entries()].sort(([a], [b]) => (a === 'أدلة أخرى') - (b === 'أدلة أخرى') || a.localeCompare(b, 'ar')).map(([prog, lin]) => ({
        prog,
        lineages: [...lin.values()].map((vs) => [...vs].sort((a, b) => versionNum(b) - versionNum(a)))
          .filter((vs) => filter === 'all' || lineState(vs) === filter)
          .sort((a, b) => a[0].name.localeCompare(b[0].name, 'ar')),
      })),
    })).map((s) => ({ ...s, programs: s.programs.filter((p) => p.lineages.length) }))
      .map((s) => ({ ...s, total: s.programs.reduce((n, p) => n + p.lineages.length, 0) }))
      .filter((s) => s.total)
  }, [guides, query, filter, superseded])
  const allLineages = useMemo(() => {
    const m = new Map(); for (const g of shown) m.set(lineageOf(g), [...(m.get(lineageOf(g)) ?? []), g]); return [...m.values()]
  }, [guides])
  const counts = { all: allLineages.length, active: allLineages.filter((vs) => lineState(vs) === 'active').length,
    collected: allLineages.filter((vs) => lineState(vs) === 'collected').length }

  const submit = async (e) => {
    e.preventDefault()
    setError(null); setSaved(null)
    try {
      const g = await addGuide({ ...form, supersedes: form.supersedes || null, effective_date: form.effective_date || null })
      setSaved(g.guide_id); setForm(EMPTY); setShowForm(false); load()
    } catch (err) { setError(err.message) }
  }

  const badge = (g) => {
    const st = stateOf(g)
    if (st === 'collected') return <span className="badge warn">قيد الإعداد</span>
    if (st === 'superseded') return <span className="badge plain">إصدار سابق</span>
    return <span className="badge ok">جاهز</span>
  }

  return (
    <main className="page">
      <div className="page-head guides-head">
        <div>
          <h2>الأدلة والنسخ</h2>
          <p>الأدلة مرتبة حسب الجهة المصدرة. <b>جاهز</b>: تُستخدم أرقامه عند تحليل أي قطعة. <b>قيد الإعداد</b>: نزّلناه من مصدره الرسمي ولم نقرأ أرقامه بعد.</p>
        </div>
        <button type="button" className="btn" onClick={() => setShowForm(!showForm)}>{showForm ? 'إغلاق النموذج' : '+ إضافة دليل'}</button>
      </div>

      {showForm && (
        <form className="card stack add-form" onSubmit={submit}>
          <div className="card-title">إضافة دليل أو نسخة جديدة</div>
          <div className="grid-3">
            <Field label="المعرّف"><input required value={form.guide_id} onChange={set('guide_id')} placeholder="مثال: RCRC-T5.2-v3.0" /></Field>
            <Field label="اسم الدليل"><input required value={form.name} onChange={set('name')} /></Field>
            <Field label="الجهة المصدرة"><input required value={form.issuing_authority} onChange={set('issuing_authority')} /></Field>
            <Field label="الإصدار"><input required value={form.version} onChange={set('version')} /></Field>
            <Field label="تاريخ السريان (إن كان معروفاً)"><input type="date" value={form.effective_date} onChange={set('effective_date')} /></Field>
            <Field label="يلغي النسخة">
              <select value={form.supersedes} onChange={set('supersedes')}>
                <option value="">لا شيء</option>
                {guides.map((g) => <option key={g.guide_id} value={g.guide_id}>{g.guide_id}</option>)}
              </select>
            </Field>
            <Field label="النطاق">
              <select value={form.scope} onChange={set('scope')}>
                <option value="general">عام</option><option value="special">خاص بمنطقة</option>
              </select>
            </Field>
            <div className="field">ينطبق على
              <div style={{ display: 'flex', gap: '1rem' }}>
                {PROJECT_TYPES.map(([v, l]) => (
                  <label key={v} style={{ display: 'flex', gap: '.3rem', color: 'var(--ink)' }}>
                    <input type="checkbox" checked={form.applies_to.includes(v)} onChange={() => toggleType(v)} />{l}
                  </label>
                ))}
              </div>
            </div>
          </div>
          <div className="muted">الدليل المضاف يُسجّل «بانتظار الاستخراج»، ولا يدخل في التحليل حتى تُستخرج اشتراطاته ويُتحقق منها.</div>
          <button className="btn">إضافة إلى السجل</button>
        </form>
      )}
      {error && <div className="alert bad">{error}</div>}
      {saved && <div className="alert info">أُضيف {saved} بانتظار الاستخراج.</div>}

      <div className="guides-tools">
        <input className="guides-search" placeholder="ابحث باسم الدليل أو رمزه، مثل: T5.2" value={query} onChange={(e) => setQuery(e.target.value)} />
        <div className="chips">
          {FILTERS.map(([k, l]) => (
            <button key={k} type="button" className={`chip ${filter === k ? 'on' : ''}`} onClick={() => setFilter(k)}>
              {l} <span className="chip-n">{counts[k]}</span>
            </button>
          ))}
        </div>
      </div>

      {sections.length === 0 && <div className="card muted">لا توجد أدلة تطابق البحث.</div>}
      {sections.map((s) => (
        <section key={s.auth} className="auth-section">
          <h3 className="auth-title">{s.auth} <span className="badge plain">{s.total} {s.total === 1 ? 'دليل' : 'أدلة'}</span></h3>
          {s.programs.map((p) => (
            <div key={p.prog} className="program">
              {p.prog && <div className="program-title">{p.prog}</div>}
              <div className="lineages">
                {p.lineages.map((vs) => (
                  <article key={vs[0].guide_id} className="card lineage">
                    <div className="lineage-head">
                      <b>{vs[0].name}</b>
                    </div>
                    <div className="lineage-row">
                      {badge(vs[0])}
                      <span className="v-num">الإصدار {vs[0].version}{yearOf(vs[0]) && !vs[0].version.includes(yearOf(vs[0])) ? ` · ${yearOf(vs[0])}` : ''}</span>
                      {vs[0].source_url && <a className="link v-link" href={vs[0].source_url} target="_blank" rel="noreferrer">المصدر الرسمي ↗</a>}
                    </div>
                    {stateOf(vs[0]) === 'collected' && vs.some((g) => stateOf(g) === 'active') &&
                      <div className="muted v-note">التحليل يستخدم الإصدار {vs.find((g) => stateOf(g) === 'active').version} حتى يجهز هذا الإصدار.</div>}
                    <button type="button" className="more" onClick={() => toggleOpen(vs[0].guide_id)}>
                      {open.has(vs[0].guide_id) ? 'إخفاء التفاصيل' : vs.length > 1 ? `التفاصيل والإصدارات السابقة (${vs.length - 1})` : 'التفاصيل'}
                    </button>
                    {open.has(vs[0].guide_id) && (
                      <ul className="versions">
                        {vs.map((g) => (
                          <li key={g.guide_id} className={`version ${stateOf(g)}`}>
                            <span className="v-num">الإصدار {g.version}</span>
                            {badge(g)}
                            <span className="muted v-meta">الرمز <bdi dir="ltr">{g.guide_id}</bdi>{g.pages ? ` · ${g.pages} صفحة` : ''}
                              {' · '}{g.scope === 'special' ? `خاص بـ${g.area ?? 'نطاق محدد'}` : 'عام'} · {g.applies_to.map(typeLabel).join('، ')}</span>
                            {g.source_url && g !== vs[0] && <a className="link v-link" href={g.source_url} target="_blank" rel="noreferrer">المصدر ↗</a>}
                            {g.notes && !isVerified(g) && <div className="muted v-note">{g.notes}</div>}
                          </li>
                        ))}
                      </ul>
                    )}
                  </article>
                ))}
              </div>
            </div>
          ))}
        </section>
      ))}
    </main>
  )
}
