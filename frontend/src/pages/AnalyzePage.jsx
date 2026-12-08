import { useState } from 'react'
import { analyze } from '../api/client'

export default function AnalyzePage() {
  const [parcelId, setParcelId] = useState('P-001')
  const [type, setType] = useState('residential')
  const [report, setReport] = useState(null)
  const [error, setError] = useState(null)

  const run = async () => {
    setError(null)
    try { setReport(await analyze({ parcel_id: parcelId, project_type: type })) }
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
      <button onClick={run}>تحليل</button>
      {error && <p className="error">{error}</p>}
      {report && (
        <>
          <h3>سجل التدقيق</h3>
          <ol>{report.audit_trail.map((a, i) => <li key={i}>{a}</li>)}</ol>
          <h3>النتائج</h3>
          <table>
            <thead><tr><th>الاشتراط</th><th>القيمة المطبقة (استرشادية)</th><th>التصنيف</th><th>السبب</th></tr></thead>
            <tbody>{report.findings.map((f) => (
              <tr key={f.metric}><td>{f.label}</td><td>{f.governing_value ?? '-'}</td><td>{f.verdict}</td><td>{f.reason}</td></tr>
            ))}</tbody>
          </table>
        </>
      )}
    </section>
  )
}
