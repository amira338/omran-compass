import { useEffect, useState } from 'react'
import { addGuide, listGuides } from '../api/client'
import { Field, PROJECT_TYPES } from '../components/ui'

const EMPTY = { guide_id: '', name: '', version: '', effective_date: '', supersedes: '',
  issuing_authority: '', scope: 'general', applies_to: ['residential'] }

export default function GuidesPage() {
  const [guides, setGuides] = useState([])
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState(null)
  const load = () => listGuides().then(setGuides).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const toggleType = (t) => setForm({ ...form, applies_to: form.applies_to.includes(t)
    ? form.applies_to.filter((x) => x !== t) : [...form.applies_to, t] })

  const superseded = new Set(guides.map((g) => g.supersedes).filter(Boolean))
  const sorted = [...guides].sort((a, b) => a.name.localeCompare(b.name, 'ar') || b.effective_date.localeCompare(a.effective_date))

  const submit = async (e) => {
    e.preventDefault()
    setError(null); setSaved(null)
    try {
      const g = await addGuide({ ...form, supersedes: form.supersedes || null })
      setSaved(g.guide_id); setForm(EMPTY); load()
    } catch (err) { setError(err.message) }
  }

  return (
    <main className="page">
      <div className="page-head">
        <h2>الأدلة والنسخ</h2>
        <p>سجل الأدلة المعتمدة، وأي نسخة سارية وأي نسخة أُلغيت.</p>
      </div>
      <div className="split" style={{ gridTemplateColumns: '1fr 340px' }}>
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <table className="data">
            <thead><tr><th>الدليل</th><th>الإصدار</th><th>تاريخ السريان</th><th>الحالة</th><th>النطاق</th></tr></thead>
            <tbody>
              {sorted.map((g) => (
                <tr key={g.guide_id}>
                  <td><b>{g.name}</b><div className="muted">{g.issuing_authority} · <bdi dir="ltr">{g.guide_id}</bdi></div></td>
                  <td className="num nowrap">{g.version}</td>
                  <td className="num nowrap"><bdi dir="ltr">{g.effective_date}</bdi></td>
                  <td>
                    {superseded.has(g.guide_id)
                      ? <span className="badge bad">ملغى</span>
                      : <span className="badge ok">ساري</span>}
                    {g.supersedes && <div className="muted">يلغي <bdi dir="ltr">{g.supersedes}</bdi></div>}
                  </td>
                  <td><span className="badge plain">{g.scope === 'special' ? 'خاص' : 'عام'}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <form className="card stack" onSubmit={submit}>
          <div className="card-title">إضافة دليل أو نسخة جديدة</div>
          <Field label="المعرّف"><input required value={form.guide_id} onChange={set('guide_id')} placeholder="مثال: RCRC-T5.2-v3.0" /></Field>
          <Field label="اسم الدليل"><input required value={form.name} onChange={set('name')} /></Field>
          <div className="grid-2">
            <Field label="الإصدار"><input required value={form.version} onChange={set('version')} /></Field>
            <Field label="تاريخ السريان"><input required type="date" value={form.effective_date} onChange={set('effective_date')} /></Field>
          </div>
          <Field label="الجهة المصدرة"><input required value={form.issuing_authority} onChange={set('issuing_authority')} /></Field>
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
          <button className="btn block">إضافة إلى السجل</button>
          {error && <div className="alert bad">{error}</div>}
          {saved && <div className="alert info">أُضيف {saved}. رفع ملف PDF وإعادة الفهرسة خطوة قادمة.</div>}
        </form>
      </div>
    </main>
  )
}
