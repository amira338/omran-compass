import { useState } from 'react'
import { analyze } from '../api/client'
import { Citation, Field, ProjectTypeSelect, VerdictBadge, VerdictTiles } from '../components/ui'

const UNITS = { coverage_ratio: '%', floors: 'دور', parking_per_unit: 'موقف' }
const unitOf = (m) => UNITS[m] ?? 'م'

export default function AnalyzePage() {
  const [form, setForm] = useState({ parcel_id: 'P-001', project_type: 'residential', street_width_m: '', unit_area_m2: '', courtyard: '' })
  const [report, setReport] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const set = (k) => (v) => setForm({ ...form, [k]: v })

  const run = async (e) => {
    e.preventDefault()
    setError(null); setLoading(true)
    try {
      setReport(await analyze({
        parcel_id: form.parcel_id.trim(), project_type: form.project_type,
        street_width_m: form.street_width_m ? Number(form.street_width_m) : null,
        unit_area_m2: form.unit_area_m2 ? Number(form.unit_area_m2) : null,
        has_courtyard: form.courtyard === '' ? null : form.courtyard === 'yes',
      }))
    } catch (err) { setError(err.message) } finally { setLoading(false) }
  }

  const counts = report ? report.findings.reduce((a, f) => ({ ...a, [f.verdict]: (a[f.verdict] ?? 0) + 1 }), {}) : {}

  return (
    <main className="page">
      <div className="page-head">
        <h2>تحليل قطعة أرض</h2>
        <p>الأدلة السارية على القطعة، والاشتراطات الرقمية من كل دليل، وتصنيف العلاقة بينها مع المصدر.</p>
      </div>
      <div className="split">
        <form className="card stack" onSubmit={run}>
          <div className="card-title">بيانات الطلب</div>
          <Field label="رقم القطعة"><input value={form.parcel_id} onChange={(e) => set('parcel_id')(e.target.value)} /></Field>
          <Field label="نوع المشروع"><ProjectTypeSelect value={form.project_type} onChange={set('project_type')} /></Field>
          <div className="grid-2">
            <Field label="عرض الشارع (م)"><input type="number" placeholder="من الطبقة" value={form.street_width_m} onChange={(e) => set('street_width_m')(e.target.value)} /></Field>
            <Field label="مساحة الوحدة (م²)"><input type="number" value={form.unit_area_m2} onChange={(e) => set('unit_area_m2')(e.target.value)} /></Field>
          </div>
          <Field label="فناء داخلي">
            <select value={form.courtyard} onChange={(e) => set('courtyard')(e.target.value)}>
              <option value="">غير محدد</option><option value="yes">نعم</option><option value="no">لا</option>
            </select>
          </Field>
          <button className="btn block" disabled={loading}>{loading ? 'جاري التحليل...' : 'حلّل القطعة'}</button>
          {error && <div className="alert bad">{error}</div>}
          <div className="muted">الحقول الاختيارية تُستخدم للاشتراطات المشروطة، وما يُترك فارغاً يظهر كبند يحتاج إدخال.</div>
        </form>

        <div className="stack">
          {!report && <div className="card muted">أدخل رقم القطعة واضغط «حلّل القطعة». القطع التجريبية: P-001 وP-002 وP-003.</div>}
          {report && (
            <>
              <div className="card">
                <div className="card-title">الأدلة السارية على {report.parcel_id}</div>
                <div className="stack">
                  {report.guides.map((g) => (
                    <div key={g.guide_id} style={{ display: 'flex', justifyContent: 'space-between', gap: '.5rem' }}>
                      <span><b>{g.name}</b><div className="muted">{g.issuing_authority}</div></span>
                      <span className="badge plain">الإصدار {g.version}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="card"><VerdictTiles counts={counts} /></div>

              <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
                <table className="data">
                  <thead><tr><th>الاشتراط</th><th>التصنيف</th><th>القيمة المطبقة</th><th>القيم في الأدلة</th></tr></thead>
                  <tbody>
                    {report.findings.map((f) => (
                      <tr key={f.metric}>
                        <td><b>{f.label}</b><div className="muted">{f.reason}</div></td>
                        <td><VerdictBadge verdict={f.verdict} /></td>
                        <td className="num">{f.governing_value != null ? `${f.governing_value} ${unitOf(f.metric)}` : '—'}</td>
                        <td className="sources">{f.requirements.map((r, i) => <Citation key={i} c={r.citation} value={r.value} unit={unitOf(f.metric)} />)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {report.precedence_clauses?.length > 0 && (
                <div className="card">
                  <div className="card-title">نصوص الأولوية الواردة في الأدلة<span className="badge plain">للعلم فقط</span></div>
                  {report.precedence_clauses.map((c) => (
                    <div key={c.guide_id}>
                      <div>{c.text}</div>
                      <div className="cite">{c.guide_name} · {c.article} · ص{c.page} (ملخص)</div>
                    </div>
                  ))}
                  <div className="muted" style={{ marginTop: '.5rem' }}>الوكيل لا يطبق هذه النصوص لحسم التعارض، ويحيل القرار للجهة المختصة.</div>
                </div>
              )}

              <div className="card">
                <details className="audit">
                  <summary>سجل التدقيق ({report.audit_trail.length} خطوة)</summary>
                  <ol>{report.audit_trail.map((a, i) => <li key={i}>{a}</li>)}</ol>
                </details>
              </div>
            </>
          )}
        </div>
      </div>
    </main>
  )
}
