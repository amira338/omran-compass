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

const FILTERS = [
  ['all', 'الكل'], ['active', 'ساري في التحليل'], ['collected', 'بانتظار الاستخراج'],
  ['superseded', 'ملغى'], ['unavailable', 'تعذّر تنزيله'],
]

export default function GuidesPage() {
  const [guides, setGuides] = useState([])
  const [form, setForm] = useState(EMPTY)
  const [showForm, setShowForm] = useState(false)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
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
  const counts = guides.reduce((a, g) => ({ ...a, [stateOf(g)]: (a[stateOf(g)] ?? 0) + 1 }), {})

  // authority -> program -> lineage -> versions (newest first)
  const sections = useMemo(() => {
    const q = query.trim()
    const keep = guides.filter((g) => (filter === 'all' || stateOf(g) === filter)
      && (!q || `${g.name} ${g.short_name ?? ''} ${g.guide_id}`.includes(q)))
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
      total: [...progs.values()].reduce((n, lin) => n + [...lin.values()].flat().length, 0),
      programs: [...progs.entries()].sort(([a], [b]) => (a === 'أدلة أخرى') - (b === 'أدلة أخرى') || a.localeCompare(b, 'ar')).map(([prog, lin]) => ({
        prog,
        lineages: [...lin.values()].map((vs) => [...vs].sort((a, b) => versionNum(b) - versionNum(a)))
          .sort((a, b) => a[0].name.localeCompare(b[0].name, 'ar')),
      })),
    }))
  }, [guides, query, filter, superseded])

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
    if (st === 'collected') return <span className="badge warn">بانتظار الاستخراج</span>
    if (st === 'unavailable') return <span className="badge plain">تعذّر تنزيله</span>
    if (st === 'superseded') return <span className="badge bad">ملغى</span>
    return <span className="badge ok">ساري في التحليل</span>
  }

  return (
    <main className="page">
      <div className="page-head guides-head">
        <div>
          <h2>الأدلة والنسخ</h2>
          <p>كل الأدلة في السجل مرتبة حسب الجهة المصدرة، وإصدارات الدليل الواحد تحت بعضها من الأحدث للأقدم.</p>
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
              {l} <span className="chip-n">{k === 'all' ? guides.length : counts[k] ?? 0}</span>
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
                      <span className="muted">{vs[0].scope === 'special' ? `خاص · ${vs[0].area ?? 'نطاق محدد'}` : 'عام'}
                        {' · '}{vs[0].applies_to.map(typeLabel).join('، ')}</span>
                    </div>
                    <ul className="versions">
                      {vs.map((g) => (
                        <li key={g.guide_id} className={`version ${stateOf(g)}`}>
                          <span className="v-num">الإصدار {g.version}{yearOf(g) && !g.version.includes(yearOf(g)) ? ` · ${yearOf(g)}` : ''}</span>
                          {badge(g)}
                          <span className="muted v-meta">
                            <bdi dir="ltr">{g.guide_id}</bdi>{g.pages ? ` · ${g.pages} صفحة` : ''}
                          </span>
                          {g.source_url && <a className="link v-link" href={g.source_url} target="_blank" rel="noreferrer">المصدر الرسمي ↗</a>}
                          {g.notes && !isVerified(g) && <div className="muted v-note">{g.notes}</div>}
                        </li>
                      ))}
                    </ul>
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
