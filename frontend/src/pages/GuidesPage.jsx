import { useEffect, useState } from 'react'
import { addGuide, listGuides } from '../api/client'

const EMPTY = { guide_id: '', name: '', version: '', effective_date: '', supersedes: '',
  issuing_authority: '', applies_to: ['residential'], zone_ids: [] }

export default function GuidesPage() {
  const [guides, setGuides] = useState([])
  const [form, setForm] = useState(EMPTY)
  const load = () => listGuides().then(setGuides).catch(() => {})
  useEffect(() => { load() }, [])

  const submit = async (e) => {
    e.preventDefault()
    await addGuide({ ...form, supersedes: form.supersedes || null })
    setForm(EMPTY); load()
  }
  const field = (k, label, type = 'text') => (
    <label>{label}<input type={type} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></label>
  )

  return (
    <section>
      <h2>إدارة الأدلة والنسخ</h2>
      <table>
        <thead><tr><th>المعرف</th><th>الاسم</th><th>النسخة</th><th>تاريخ السريان</th><th>يلغي</th><th>الجهة</th></tr></thead>
        <tbody>{guides.map((g) => (
          <tr key={g.guide_id}><td>{g.guide_id}</td><td>{g.name}</td><td>{g.version}</td>
            <td>{g.effective_date}</td><td>{g.supersedes ?? '-'}</td><td>{g.issuing_authority}</td></tr>
        ))}</tbody>
      </table>
      <h3>إضافة دليل جديد</h3>
      <form onSubmit={submit}>
        {field('guide_id', 'المعرف')}{field('name', 'الاسم')}{field('version', 'النسخة')}
        {field('effective_date', 'تاريخ السريان', 'date')}{field('supersedes', 'يلغي (معرف)')}
        {field('issuing_authority', 'الجهة المصدرة')}
        {/* TODO: PDF upload + reindex */}
        <button type="submit">إضافة وإعادة الفهرسة</button>
      </form>
    </section>
  )
}
