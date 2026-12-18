import { Link } from 'react-router-dom'
import { EXAMPLES } from '../features/examples'

const STEPS: [string, string][] = [
  ['حدّد أرضك', 'من «حلّل أرضك» ارسم حدود القطعة على الخريطة بالضغط على أركانها، أو ابحث عن الحي أولًا من «استكشف الخريطة».'],
  ['أدخل بيانات مشروعك', 'نوع المشروع والأدوار والارتفاع والارتدادات والمواقف. الأرقام الباهتة في الحقول أمثلة فقط.'],
  ['تابع الوكيل', 'يجمع الأدلة السارية على أرضك، ويستخرج اشتراطاتها، ويقارن مشروعك بالأشد منها، ويوثق كل رقم بالدليل والمادة والصفحة.'],
  ['راجع النتيجة', 'أهم الأرقام لقطعتك، وجدول الاشتراطات، وما يحتاج تفسيرًا. وإذا تعارض دليلان أحالهما للجهة المختصة، وتقدر تجهز رسالة لها من «تواصل مع مختص».'],
]

export default function HelpPage() {
  return (
    <div className="o-page">
      <header className="o-top"><h1 className="o-crumb">كيف أستخدمها</h1></header>
      <div className="o-page-body o-narrow">
        <section className="o-card o-pad">
          <h2 className="o-h2">أربع خطوات</h2>
          <ol className="o-steps-help">
            {STEPS.map(([t, d], i) => (
              <li key={t}><span className="o-num">{(i + 1).toLocaleString('ar-SA')}</span><div><b>{t}</b><p className="o-muted">{d}</p></div></li>
            ))}
          </ol>
        </section>
        <section className="o-card o-pad">
          <h2 className="o-h2">جرّب مثالًا جاهزًا</h2>
          <p className="o-muted o-small">قطع تجريبية مرسومة للعرض، ومعها مشروع جاهز.</p>
          <div className="o-help-ex">
            {EXAMPLES.map((e) => (
              <Link key={e.id} to={`/analyze?example=${e.id}`} className="o-help-card">
                <b>{e.title}</b><span className="o-muted o-small">{e.sub}</span>
                <span className={`o-chip ${e.chip.cls}`}><i aria-hidden="true" />{e.chip.label}</span>
              </Link>
            ))}
          </div>
        </section>
        <section className="o-card o-pad">
          <h2 className="o-h2">تذكير</h2>
          <p className="o-muted">التقرير استرشادي ولا يغني عن قرار الجهة المختصة. الوكيل لا يحسم أي تعارض بين الأدلة بنفسه.</p>
        </section>
      </div>
    </div>
  )
}
