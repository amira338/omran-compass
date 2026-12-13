import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { analyze } from '../api/client'
import { Citation, Field, ProjectTypeSelect, VerdictBadge, VerdictTiles } from '../components/ui'

const UNITS = { coverage_ratio: '%', floors: 'دور', parking_per_unit: 'موقف' }
const unitOf = (m) => UNITS[m] ?? 'م'

export default function AnalyzePage() {
  // A parcel drawn on the map arrives here in router state (memory only, never stored)
  const drawn = useLocation().state
  const [form, setForm] = useState({ parcel_id: 'P-001', project_type: drawn?.request?.project_type ?? 'residential',
    street_width_m: drawn?.request?.street_width_m ?? '', unit_area_m2: '',
    courtyard: drawn?.request?.has_courtyard == null ? '' : drawn.request.has_courtyard ? 'yes' : 'no' })
  const [report, setReport] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const set = (k) => (v) => setForm({ ...form, [k]: v })

  const run = async (e) => {
    e.preventDefault()
    setError(null); setLoading(true)
    try {
      const g = drawn?.request?.parcel_geometry
      setReport(await analyze({
        ...(g ? { parcel_geometry: g, front_side: drawn.request.front_side } : { parcel_id: form.parcel_id.trim() }),
        project_type: form.project_type,
        street_width_m: form.street_width_m ? Number(form.street_width_m) : null,
        unit_area_m2: form.unit_area_m2 ? Number(form.unit_area_m2) : null,
        has_courtyard: form.courtyard === '' ? null : form.courtyard === 'yes',
      }))
    } catch (err) { setError(err.message) } finally { setLoading(false) }
  }

  useEffect(() => {
    if (!drawn?.request) return
    setLoading(true)
    analyze(drawn.request).then(setReport).catch((err) => setError(err.message)).finally(() => setLoading(false))
  }, [drawn])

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
          {drawn?.request?.parcel_geometry
            ? <div className="alert info">تحليل {drawn.label}. لتغيير القطعة ارجع إلى <Link to="/envelope">الخريطة</Link>.</div>
            : <Field label="رقم القطعة التجريبية"><input value={form.parcel_id} onChange={(e) => set('parcel_id')(e.target.value)} /></Field>}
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
          {!report && <div className="card muted">أدخل رقم قطعة تجريبية (P-001 أو P-002 أو P-003) واضغط «حلّل القطعة»، أو <Link to="/envelope">ارسم قطعتك الحقيقية على الخريطة</Link>.</div>}
          {report && (
            <>
              <div className="card">
                <div className="card-title">الأدلة السارية على {report.parcel_id === 'drawn' ? (drawn?.label ?? 'قطعتك') : `${report.parcel_id} (تجريبية)`}</div>
                <div className="stack">
                  {report.guides.map((g) => (
                    <div key={g.guide_id} style={{ display: 'flex', justifyContent: 'space-between', gap: '.5rem' }}>
                      <span><b>{g.name}</b><div className="muted">{g.issuing_authority}</div></span>
                      <span className="badge plain">الإصدار {g.version}</span>
                    </div>
                  ))}
                </div>
              </div>

              {report.parcel?.approximate_zones?.length > 0 && (
                <div className="alert warn-box">
                  تحذير: القطعة وقعت داخل نطاق {report.parcel?.approximate_zones.join('، ')}. حدود هذا النطاق في العرض تقريبية وليست طبقة رسمية،
                  فتأكد من انطباق الدليل الخاص على القطعة من الهيئة الملكية لمدينة الرياض قبل الاعتماد عليه.
                </div>
              )}
              {report.newer_versions?.map((n) => <div key={n.newer_id} className="alert info">{n.message}</div>)}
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
