import { Link, useNavigate } from 'react-router-dom'
import { analyses, dateAr, useLocal } from '../features/local/store'
import { fmt } from '../features/agent/model'

const LAND_USE = { residential: 'سكني', commercial: 'تجاري', mixed: 'مختلط' } as const

export default function MyAnalysesPage() {
  const list = useLocal(() => analyses.list())
  const navigate = useNavigate()
  return (
    <div className="o-page">
      <header className="o-top"><h1 className="o-crumb">تحليلاتي</h1></header>
      <div className="o-page-body">
        <p className="o-lock">🔒 محفوظة في متصفحك فقط، ولا تُرسل لأي مكان. يُعاد التحليل عند فتحها على آخر نسخ الأدلة.</p>
        {list.length === 0 ? (
          <section className="o-card o-empty">
            <b>لا توجد تحليلات محفوظة</b>
            <p className="o-muted">بعد انتهاء التحليل اضغط «☆ احفظ في تحليلاتي» لتجده هنا.</p>
            <Link to="/analyze" className="o-btn">حلّل أرضك ←</Link>
          </section>
        ) : (
          <div className="o-saved">
            {list.map((a) => (
              <article key={a.id} className="o-card o-pad o-saved-card">
                <div>
                  <b>{a.parcelLabel}</b>
                  <div className="o-muted o-small">{[LAND_USE[a.landUse], a.area_m2 != null && `${fmt(a.area_m2, 0)} م²`, dateAr(a.savedAt)].filter(Boolean).join(' · ')}</div>
                  {a.guides.length > 0 && <div className="o-muted o-small">{a.guides.join(' · ')}</div>}
                </div>
                {a.counts && (
                  <div className="o-saved-counts">
                    <span className="o-chip ok"><i />{fmt(a.counts.ok)} متوافق</span>
                    <span className="o-chip bad"><i />{fmt(a.counts.bad)} مخالف</span>
                    <span className="o-chip warn"><i />{fmt(a.counts.warn)} يحتاج تفسير</span>
                    {a.counts.ref > 0 && <span className="o-chip ref"><i />{fmt(a.counts.ref)} تعارض محال</span>}
                  </div>
                )}
                <div className="o-row">
                  <button type="button" className="o-btn sm" onClick={() => navigate('/analyze', { state: { saved: a } })}>افتح التحليل</button>
                  <button type="button" className="o-btn ghost sm" onClick={() => {
                    if (window.confirm('حذف هذا التحليل من متصفحك؟')) analyses.remove(a.id) }}>حذف</button>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
