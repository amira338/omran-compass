import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { healthOnce, type Health } from '../api'

interface Usage { calls: number; cached: number; cache_hit_rate: number | null; input_tokens: number; output_tokens: number;
  explanation_cache_entries?: number }

const BASE: string = import.meta.env.VITE_API_URL ?? ''
const n = (x: number) => x.toLocaleString('ar-SA-u-nu-latn')

const PRINCIPLES = [
  ['الوكيل لا يحسم التعارض', 'إذا تعارض دليلان ولا يمكن الالتزام بهما معًا، يعرض الاثنين بمصدرهما ويحيل القرار للجهة المختصة.'],
  ['كل رقم بمصدره', 'كل اشتراط في التقرير موثق باسم الدليل ورقم المادة والصفحة، ويمكن فتح نص المادة كما ورد في الدليل.'],
  ['الأحكام بقواعد ثابتة', 'المقارنة بين مشروعك والاشتراطات تتم بقواعد ثابتة، والذكاء الاصطناعي لا يغيّر أي حكم ولا يضيف أرقامًا.'],
  ['التقرير استرشادي', 'لا يغني عن قرار أمانة منطقة الرياض أو الهيئة الملكية لمدينة الرياض في نطاقاتها.'],
  ['لا نحفظ بياناتك', 'القطعة والمشروع يبقيان في ذاكرة هذه الصفحة فقط، ويُرسلان للتحليل دون حفظ.'],
]

/** About the platform; the technical details (audit, versions, evaluation, usage) live here, not in the nav. */
export default function AboutPage() {
  const [health, setHealth] = useState<Health | null | undefined>(undefined)
  const [usage, setUsage] = useState<Usage | null>(null)
  useEffect(() => {
    healthOnce().then(setHealth)
    fetch(`${BASE}/api/usage`).then((r) => (r.ok ? r.json() : null)).then(setUsage).catch(() => setUsage(null))
  }, [])

  return (
    <div className="o-page">
      <header className="o-top"><h1 className="o-crumb">عن المنصة</h1></header>
      <div className="o-page-body o-narrow">
        <section className="o-card o-pad">
          <h2 className="o-h2">بوصلة العمران</h2>
          <p className="o-lead">وكيل يقرأ الأدلة والاشتراطات العمرانية السارية على قطعة أرض في الرياض: يحدد الأدلة حسب الموقع
            ونوع المشروع وآخر نسخة معتمدة، ويستخرج اشتراطاتها الرقمية، ويقارن مشروعك بالأشد منها، ويوثق كل نتيجة بمصدرها.</p>
          <Link to="/analyze" className="o-btn">حلّل أرضك ←</Link>
        </section>

        <section className="o-card o-pad">
          <h2 className="o-h2">مبادئ العمل</h2>
          <ul className="o-principles">
            {PRINCIPLES.map(([t, d]) => <li key={t}><b>{t}</b><span className="o-muted">{d}</span></li>)}
          </ul>
        </section>

        <section className="o-card o-pad">
          <h2 className="o-h2">تفاصيل تقنية</h2>
          <details className="o-details">
            <summary>سجل التدقيق</summary>
            <p>كل تحليل يعرض «سجل التدقيق»: خطوات الوكيل بالترتيب (تحديد الموقع، الأدلة السارية والمستبعدة، الاشتراطات، الفحص،
              نصوص المواد) وسبب كل نتيجة. افتحه من زر «سجل التدقيق» بعد انتهاء التحليل، ويُطبع مع التقرير.</p>
          </details>
          <details className="o-details">
            <summary>النسخ والإصدارات</summary>
            <p>لكل دليل رقم إصدار وتاريخ سريان والنسخة التي يلغيها والجهة المصدرة. النسخ الملغاة تُستبعد من التحليل،
              وإذا صدرت نسخة أحدث لم تُستخرج اشتراطاتها بعد يُنبَّه إلى ذلك في النتيجة. تجد الأدلة وإصداراتها في <Link className="link" to="/guides">مكتبة الأدلة</Link>.</p>
          </details>
          <details className="o-details">
            <summary>التقييم</summary>
            <p>يُقاس الوكيل بمجموعة أسئلة مرجعية (Golden dataset) ودقة الاستشهاد بالدليل والصفحة، وبحالات تعارض معروفة بين الأدلة.
              ملفات التقييم وتشغيلها في مجلد <bdi dir="ltr">backend/eval/</bdi> في المستودع.</p>
          </details>
          <details className="o-details">
            <summary>حالة الخادم واستهلاك النموذج</summary>
            {health === undefined ? <p className="o-muted">جاري التحقق…</p> : health === null ? <p className="o-muted">تعذر الاتصال بالخادم.</p> : (
              <dl className="kv">
                <dt>مزوّد النموذج</dt><dd>{health.llm_provider}{health.llm_available ? '' : ' (غير متاح؛ الشرح بقوالب ثابتة)'}</dd>
                <dt>وضع بدون إنترنت</dt><dd>{health.offline ? 'مفعّل: لا تُطلب خريطة أساس ولا أي خدمة خارجية' : 'غير مفعّل'}</dd>
                {usage && <>
                  <dt>استدعاءات النموذج</dt><dd>{n(usage.calls)} (منها {n(usage.cached)} من الذاكرة المؤقتة)</dd>
                  <dt>الرموز</dt><dd>{n(usage.input_tokens)} داخلة · {n(usage.output_tokens)} خارجة</dd>
                </>}
              </dl>
            )}
            <p className="o-muted">الأرقام منذ تشغيل الخادم، في الذاكرة فقط، ولا تتضمن أي نص من الأسئلة أو الإجابات.</p>
          </details>
        </section>
      </div>
    </div>
  )
}
