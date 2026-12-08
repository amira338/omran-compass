import { useState } from 'react'
import { analyze } from '../api/client'

export default function AnalyzePage() {
  const [parcelId, setParcelId] = useState('P-001')
  const [type, setType] = useState('residential')
  const [streetWidth, setStreetWidth] = useState('')
  const [unitArea, setUnitArea] = useState('')
  const [courtyard, setCourtyard] = useState('')
  const [report, setReport] = useState(null)
  const [error, setError] = useState(null)

  const run = async () => {
    setError(null)
    try { setReport(await analyze({
      parcel_id: parcelId, project_type: type,
      street_width_m: streetWidth ? Number(streetWidth) : null,
      unit_area_m2: unitArea ? Number(unitArea) : null,
      has_courtyard: courtyard === '' ? null : courtyard === 'yes',
    })) }
    catch (e) { setError(e.message) }
  }

  return (
    <section>
      <h2>تحليل قطعة أرض</h2>
      <label>رقم القطعة <input value={parcelId} onChange={(e) => setParcelId(e.target.value)} /></label>
      <label>نوع المشروع
        <select value={type} onChange={(e) => setType(e.target.value)}>
          <option value="residential">سكني</option>
          <option value="commercial">تجاري</option>
          <option value="mixed">مختلط</option>
        </select>
      </label>
      <label>عرض الشارع (م، اختياري) <input type="number" value={streetWidth} onChange={(e) => setStreetWidth(e.target.value)} /></label>
      <label>مساحة الوحدة السكنية (م²) <input type="number" value={unitArea} onChange={(e) => setUnitArea(e.target.value)} /></label>
      <label>فناء داخلي
        <select value={courtyard} onChange={(e) => setCourtyard(e.target.value)}>
          <option value="">غير محدد</option><option value="yes">نعم</option><option value="no">لا</option>
        </select>
      </label>
      <button onClick={run}>تحليل</button>
      {error && <p className="error">{error}</p>}
      {report && (
        <>
          {report.precedence_clauses?.length > 0 && (<>
            <h3>نصوص الأولوية الواردة في الأدلة (للعلم، ولا يطبقها الوكيل)</h3>
            <ul>{report.precedence_clauses.map((c) => (
              <li key={c.guide_id}>{c.guide_name}، {c.article}، ص{c.page} (ملخص): {c.text}</li>
            ))}</ul>
          </>)}
          <h3>سجل التدقيق</h3>
          <ol>{report.audit_trail.map((a, i) => <li key={i}>{a}</li>)}</ol>
          <h3>النتائج</h3>
          <table>
            <thead><tr><th>الاشتراط</th><th>القيمة المطبقة (استرشادية)</th><th>التصنيف</th><th>السبب</th><th>المصادر</th></tr></thead>
            <tbody>{report.findings.map((f) => (
              <tr key={f.metric}><td>{f.label}</td><td>{f.governing_value ?? '-'}</td><td>{f.verdict}</td><td>{f.reason}</td>
                <td>{f.requirements.map((r, i) => (
                  <div key={i}>{r.citation.guide_name}، {r.citation.article}، ص{r.citation.printed_page ?? r.citation.page}: {r.value ?? '؟'}</div>
                ))}</td></tr>
            ))}</tbody>
          </table>
        </>
      )}
    </section>
  )
}
