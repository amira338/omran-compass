import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { addGuide, listGuides } from '../api'
import { Field, LAND_TYPES, PROJECT_TYPES, landTypeLabel, sortLandTypes } from '../components/ui'
import GuideSearch from '../features/sources/GuideSearch'

const EMPTY = { guide_id: '', name: '', version: '', effective_date: '', supersedes: '',
  issuing_authority: '', scope: 'general', applies_to: ['residential'] }

// Sections in display order; anything else falls under its own authority name
const AUTHORITY_ORDER = ['الهيئة الملكية لمدينة الرياض', 'وزارة البلديات والإسكان', 'مؤسسة المسار الرياضي']
// official texts kept for reading (laws, fees, road and health rules), not used in parcel analysis
const REFERENCE = 'مراجع وأنظمة عامة'
const ROW_TAGS = 3 // tags shown on a row; the rest as "+n"

/** a row's tags: the selected filter tags first, then display order; at most ROW_TAGS and "+n" */
function RowTags({ tags = [], selected }) {
  const all = sortLandTypes(tags).sort((a, b) => selected.includes(b) - selected.includes(a))
  const rest = all.slice(ROW_TAGS)
  return (
    <span className="lineage-tags">
      {all.slice(0, ROW_TAGS).map((t) => <span key={t} className={`gd-tag${selected.includes(t) ? ' on' : ''}`}>{landTypeLabel(t)}</span>)}
      {rest.length > 0 && <span className="gd-tag more-tags" dir="ltr" title={rest.map(landTypeLabel).join('، ')}>+{rest.length}</span>}
    </span>
  )
}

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
// short one-line version label: "منشور 2025-11" -> "نُشر 2025-11", "تعديل ..." as is, else "الإصدار X · year"
function versionLabel(g) {
  const v = g.version.trim()
  if (v.startsWith('منشور ')) return `نُشر \u2066${v.slice(6)}\u2069`
  if (v.startsWith('تعديل')) return v
  const y = yearOf(g)
  return `الإصدار ${v}${y && !v.includes(y) ? ` · ${y}` : ''}`
}


export default function GuidesPage() {
  const [guides, setGuides] = useState([])
  const [form, setForm] = useState(EMPTY)
  const [showForm, setShowForm] = useState(false)
  const [query, setQuery] = useState('')
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState(null)
  const load = () => listGuides().then(setGuides).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const toggleType = (t) => setForm({ ...form, applies_to: form.applies_to.includes(t)
    ? form.applies_to.filter((x) => x !== t) : [...form.applies_to, t] })

  const shown = guides.filter((g) => g.status !== 'unavailable')
  // selected land-use tags, kept in the address (/guides?type=fuel,vehicles) so a filtered list can be shared;
  // a guide shows if it has any of them
  const [params, setParams] = useSearchParams()
  const types = useMemo(() => (params.get('type') ?? '').split(',').filter(Boolean), [params])
  const setTypes = (ts) => setParams((p) => {
    const next = new URLSearchParams(p)
    if (ts.length) next.set('type', ts.join(',')); else next.delete('type')
    return next
  }, { replace: true })
  const toggleFilter = (t) => setTypes(types.includes(t) ? types.filter((x) => x !== t) : [...types, t])

  // guides matching the name search (before the tag filter), and per tag how many rows (lineages) have it
  const byName = useMemo(() => {
    const q = query.trim()
    return shown.filter((g) => !q || `${g.name} ${g.short_name ?? ''} ${g.guide_id}`.includes(q))
  }, [guides, query])
  const tagCounts = useMemo(() => {
    const rows = new Map()
    for (const g of byName) for (const t of g.land_types ?? []) {
      if (!rows.has(t)) rows.set(t, new Set())
      rows.get(t).add(`${g.issuing_authority}|${lineageOf(g)}`)
    }
    return Object.fromEntries([...rows].map(([t, s]) => [t, s.size]))
  }, [byName])
  const inLibrary = useMemo(() => new Set(shown.flatMap((g) => g.land_types ?? [])), [guides]) // tags with a guide

  // authority -> program -> lineage -> versions (newest first); reference texts in their own last section
  const sections = useMemo(() => {
    const keep = byName.filter((g) => !types.length || (g.land_types ?? []).some((t) => types.includes(t)))
    const byAuth = new Map()
    for (const g of keep) {
      const auth = g.shelf === 'reference' ? REFERENCE : g.issuing_authority
      if (!byAuth.has(auth)) byAuth.set(auth, new Map())
      const prog = programOf(g) ?? ''
      const progs = byAuth.get(auth)
      if (!progs.has(prog)) progs.set(prog, new Map())
      const lin = progs.get(prog)
      const key = lineageOf(g)
      lin.set(key, [...(lin.get(key) ?? []), g])
    }
    const rank = (a) => (a === REFERENCE ? 100 : AUTHORITY_ORDER.indexOf(a) + 1 || 99)
    return [...byAuth.entries()].sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b, 'ar')).map(([auth, progs]) => ({
      auth,
      programs: [...progs.entries()].sort(([a], [b]) => (a === 'أدلة أخرى') - (b === 'أدلة أخرى') || a.localeCompare(b, 'ar')).map(([prog, lin]) => ({
        prog,
        lineages: [...lin.values()].map((vs) => [...vs].sort((a, b) => versionNum(b) - versionNum(a)))
          .sort((a, b) => a[0].name.localeCompare(b[0].name, 'ar')),
      })),
    })).map((s) => ({ ...s, programs: s.programs.filter((p) => p.lineages.length) }))
      .map((s) => ({ ...s, total: s.programs.reduce((n, p) => n + p.lineages.length, 0) }))
      .filter((s) => s.total)
  }, [byName, types])

  const submit = async (e) => {
    e.preventDefault()
    setError(null); setSaved(null)
    try {
      const g = await addGuide({ ...form, supersedes: form.supersedes || null, effective_date: form.effective_date || null })
      setSaved(g.guide_id); setForm(EMPTY); setShowForm(false); load()
    } catch (err) { setError(err.message) }
  }

  return (
    <div className="o-page">
    <header className="o-top">
      <h1 className="o-crumb">مكتبة الأدلة</h1>
      <button type="button" className="o-btn ghost o-push" onClick={() => setShowForm(!showForm)}>{showForm ? 'إغلاق النموذج' : '+ إضافة دليل'}</button>
    </header>
    <main className="page">

      <GuideSearch />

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
                    <button className="btn">إضافة إلى السجل</button>
        </form>
      )}
      {error && <div className="alert bad">{error}</div>}
      {saved && <div className="alert info">أُضيف {saved} إلى السجل.</div>}

      <div className="guides-tools">
        <input className="guides-search" placeholder="ابحث باسم الدليل أو رمزه، مثل: T5.2" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      <div className="type-filter" role="group" aria-label="نوع الأرض أو النشاط">
        <span className="type-filter-label">نوع الأرض:</span>
        <button type="button" className={`chip${types.length ? '' : ' on'}`} aria-pressed={!types.length} onClick={() => setTypes([])}>الكل</button>
        {LAND_TYPES.filter(([t]) => inLibrary.has(t)).map(([t, label]) => {
          const n = tagCounts[t] ?? 0
          const on = types.includes(t)
          return (
            <button key={t} type="button" className={`chip${on ? ' on' : ''}`} aria-pressed={on}
              disabled={!n && !on} onClick={() => toggleFilter(t)}>
              {label}
            </button>
          )
        })}
      </div>

      {sections.length === 0 && <div className="card muted">لا توجد أدلة تطابق البحث.</div>}
      {sections.map((s) => (
        <section key={s.auth} className="auth-section">
          <h3 className="auth-title">{s.auth} <span className="badge plain">{s.total} {s.total === 1 ? 'دليل' : 'أدلة'}</span></h3>
          {s.auth === REFERENCE && <p className="o-muted auth-note">أنظمة ولوائح رسمية للقراءة والرجوع إليها، ولا تدخل في تحليل الأرض.</p>}
          {s.programs.map((p) => (
            <div key={p.prog} className="program">
              {p.prog && <div className="program-title">{p.prog}</div>}
              <div className="lineages">
                {p.lineages.map((vs) => (
                  <article key={vs[0].guide_id} className="card lineage">
                    <div className="lineage-main">
                      <span className="lineage-head">
                        <Link className="lineage-name" to={`/guides/${encodeURIComponent(vs[0].guide_id)}`}>{vs[0].name}</Link>
                        <RowTags tags={vs[0].land_types} selected={types} />
                      </span>
                      <span className="v-num lineage-ver" title={vs[0].version}>{versionLabel(vs[0])}</span>
                      <span className="lineage-link">{vs[0].source_url && <a className="link" href={vs[0].source_url} target="_blank" rel="noreferrer">المصدر الرسمي ↗</a>}</span>
                      <Link className="more" to={`/guides/${encodeURIComponent(vs[0].guide_id)}`}>
                        {vs.length > 1 ? `التفاصيل والإصدارات السابقة (${vs.length - 1})` : 'التفاصيل'}
                      </Link>
                    </div>
                  </article>
                ))}
              </div>
            </div>
          ))}
        </section>
      ))}
    </main>
    </div>
  )
}
