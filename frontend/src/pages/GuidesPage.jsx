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

  const verified = (g) => (g.status ?? 'verified') === 'verified'
  // cancelled = superseded by a verified version; a newer version that is only collected is shown as a notice
  const superseded = new Set(guides.filter(verified).map((g) => g.supersedes).filter(Boolean))
  const newerPending = new Set(guides.filter((g) => !verified(g)).map((g) => g.supersedes).filter(Boolean))
  const ORDER = { verified: 0, collected: 1, unavailable: 2 }
  const sorted = [...guides].sort((a, b) => (ORDER[a.status] ?? 0) - (ORDER[b.status] ?? 0)
    || a.issuing_authority.localeCompare(b.issuing_authority, 'ar') || a.name.localeCompare(b.name, 'ar')
    || (b.effective_date ?? '').localeCompare(a.effective_date ?? ''))
  const count = (st) => guides.filter((g) => (g.status ?? 'verified') === st).length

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
        <p>سجل الأدلة، وأي نسخة سارية وأي نسخة أُلغيت.
          {' '}<b>{count('verified')}</b> مستخرج ومُتحقق منه ويدخل في التحليل،
          {' '}<b>{count('collected')}</b> مجموع من مصدره الرسمي بانتظار الاستخراج،
          {' '}<b>{count('unavailable')}</b> تعذّر تنزيله.</p>
      </div>
      <div className="split" style={{ gridTemplateColumns: '1fr 340px' }}>
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <table className="data">
            <thead><tr><th>الدليل</th><th>الإصدار</th><th>تاريخ السريان</th><th>الحالة</th><th>النطاق</th></tr></thead>
            <tbody>
              {sorted.map((g) => (
                <tr key={g.guide_id}>
                  <td><b>{g.name}</b><div className="muted">{g.issuing_authority}{g.area && g.scope === 'special' ? ` · ${g.area}` : ''} · <bdi dir="ltr">{g.guide_id}</bdi>
                    {g.pages ? ` · ${g.pages} صفحة` : ''}
                    {g.source_url && <> · <a className="link" href={g.source_url} target="_blank" rel="noreferrer">المصدر الرسمي ↗</a></>}</div></td>
                  <td className="num nowrap">{g.version}</td>
                  <td className="num nowrap">{g.effective_date ? <bdi dir="ltr">{g.effective_date}</bdi> : <span className="muted">لم يُتحقق بعد</span>}</td>
                  <td>
                    {g.status === 'collected' ? <span className="badge warn">بانتظار الاستخراج</span>
                      : g.status === 'unavailable' ? <span className="badge plain">تعذّر التنزيل</span>
                      : superseded.has(g.guide_id) ? <span className="badge bad">ملغى</span>
                      : <span className="badge ok">ساري</span>}
                    {verified(g) && !superseded.has(g.guide_id) && newerPending.has(g.guide_id) && <div className="muted">يوجد إصدار أحدث بانتظار الاستخراج</div>}
                    {g.notes && !verified(g) && <div className="muted">{g.notes}</div>}
                    {g.supersedes && <div className="muted">{verified(g) ? 'يلغي' : 'أحدث من'} <bdi dir="ltr">{g.supersedes}</bdi></div>}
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
