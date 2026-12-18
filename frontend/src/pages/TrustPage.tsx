import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { healthOnce, type Health } from '../api'

interface Usage { calls: number; cached: number; cache_hit_rate: number | null; input_tokens: number; output_tokens: number }

const BASE: string = import.meta.env.VITE_API_URL ?? ''
const n = (x: number) => x.toLocaleString('ar-SA-u-nu-latn')

/* The evaluation numbers are copied from a real run of `python eval/run_eval.py` (backend/, 2026-12-18),
   over backend/eval/golden_set.jsonl. No API exposes them yet, so they are fixed here with their date;
   anything not measured says so instead of showing a number. */
const EVAL_DATE = '18 ديسمبر 2026'
const EVAL: { label: string; value: string | null; note: string }[] = [
  { label: 'الأسئلة المرجعية', value: '10', note: 'كل سؤال جوابه في جدول متحقق منه، ومعه الدليل والصفحة الصحيحة' },
  { label: 'الصفحة الصحيحة ضمن أول 5 نتائج', value: '80%', note: 'عند البحث داخل الدليل المعني، وهي طريقة «نص المادة»' },
  { label: 'نفسها عند البحث في كل الأدلة', value: '20%', note: 'أدلة وادي حنيفة ونسخها متشابهة جدًا' },
  { label: 'حالات تعارض معروفة', value: '7', note: 'تُفحص آليًا في اختبارات الخادم مع كل تعديل' },
  { label: 'دقة الاستشهاد في التقرير', value: null, note: 'لم تُقس بمقياس مستقل بعد' },
]

const RULES = [
  ['لا يحسم أي تعارض', 'إذا تعارض دليلان ولا يمكن الالتزام بهما معًا، يعرض الاثنين بمصدرهما ويحيله للجهة المختصة.'],
  ['كل رقم مربوط بمصدره', 'كل اشتراط موثق باسم الدليل ورقم المادة والصفحة، وتقدر تفتح نص المادة كما ورد.'],
  ['آخر نسخة معتمدة', 'النسخ الملغاة تُستبعد، وإذا صدرت نسخة أحدث لم تُستخرج اشتراطاتها بعد يُنبَّه لذلك.'],
  ['التقرير استرشادي', 'لا يغني عن قرار أمانة منطقة الرياض أو الهيئة الملكية لمدينة الرياض في نطاقاتها.'],
  ['لا يرسل موقع قطعتك لأي نموذج لغوي خارجي', 'الأحكام بقواعد ثابتة، والشرح المختصر لا يرى إلا البند ونتيجته ونص المادة.'],
]

export default function TrustPage() {
  const [health, setHealth] = useState<Health | null | undefined>(undefined)
  const [usage, setUsage] = useState<Usage | null>(null)
  useEffect(() => {
    healthOnce().then(setHealth)
    fetch(`${BASE}/api/usage`).then((r) => (r.ok ? r.json() : null)).then(setUsage).catch(() => setUsage(null))
  }, [])

  return (
    <div className="o-page">
      <header className="o-top"><h1 className="o-crumb">موثوقية الوكيل</h1></header>
      <div className="o-page-body o-narrow">
        <section className="o-card o-pad">
          <h2 className="o-h2">قواعد ثابتة لا يخرج عنها</h2>
          <ul className="o-principles">
            {RULES.map(([t, d]) => <li key={t}><b>{t}</b><span className="o-muted">{d}</span></li>)}
          </ul>
        </section>

        <section className="o-card o-pad">
          <h2 className="o-h2">التقييم</h2>
          <p className="o-muted o-small">آخر قياس: {EVAL_DATE}، بتشغيل ملفات التقييم في <bdi dir="ltr">backend/eval/</bdi>.</p>
          <div className="o-eval">
            {EVAL.map((e) => (
              <div key={e.label} className={`o-eval-t ${e.value == null ? 'none' : ''}`}>
                <b>{e.value ?? 'لم يُقيَّم بعد'}</b><span>{e.label}</span><small className="o-muted">{e.note}</small>
              </div>
            ))}
          </div>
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
            <p>لكل دليل رقم إصدار وتاريخ سريان والنسخة التي يلغيها والجهة المصدرة. تجد الأدلة وإصداراتها في <Link className="link" to="/guides">مكتبة الأدلة</Link>،
              والاختلافات المرصودة بين الأدلة في <Link className="link" to="/conflicts">سجل التعارضات</Link>.</p>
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
