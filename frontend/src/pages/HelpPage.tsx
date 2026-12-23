import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { EXAMPLES } from '../features/examples'

/* «دليل المستخدم»: one guide for the whole platform, instead of a hint under every field. */

const SECTIONS: [string, string][] = [
  ['start', 'ابدأ: حدّد أرضك'],
  ['project-data', 'بيانات مشروعك'],
  ['results', 'اقرأ النتائج'],
  ['whatif', 'ماذا لو؟ والغلاف ثلاثي الأبعاد'],
  ['specialist', 'التواصل مع المختص'],
  ['saved', 'تحليلاتي والتقرير'],
  ['library', 'مكتبة الأدلة وسجل التعارضات'],
  ['ask', 'اسأل البوصلة'],
  ['privacy', 'الخصوصية'],
]

const FIELDS: [string, string][] = [
  ['نوع المشروع', 'ما الذي ستبنيه: سكني أو تجاري أو مختلط.'],
  ['نوع المبنى', 'فيلا أو عمارة شقق. أرقام الفيلا غير أرقام العمارة في نسبة البناء والارتدادات والمواقف.'],
  ['نوع النشاط', 'للتجاري والمختلط: مكاتب، مطعم، محل وغيرها. عدد المواقف يختلف حسب النشاط.'],
  ['منطقة لها كود خاص', 'إذا كانت أرضك في وادي حنيفة أو المسار الرياضي وتعرف رمز المنطقة (مثل T4.1) فاختره لتدخل أرقام كودها.'],
  ['واجهة القطعة على الشارع', 'الجهة التي يطل منها الشارع على أرضك. إذا كان الشارع جنوب الأرض فاختر «جنوب».'],
  ['عرض الشارع', 'تجده غالبًا في الكروكي أو المخطط التنظيمي. اختياري، اتركه فارغًا إن لم تعرفه.'],
  ['ارتفاع المبنى', 'من الأرض إلى أعلى نقطة في المبنى بالمتر. لا يُحسب تلقائيًا لأن ارتفاع الدور يختلف من تصميم لآخر.'],
  ['عدد الأدوار', 'كم دورًا ستبني.'],
  ['الارتدادات', 'المسافة الفاضية بين المبنى وحد الأرض: الأمامي جهة الشارع، والخلفي عكسه، والجانبي يمينًا ويسارًا.'],
  ['مساحة الدور الأرضي', 'المساحة التي يغطيها المبنى من الأرض. تُحسب تلقائيًا من شكل قطعتك بعد طرح الارتدادات.'],
  ['إجمالي المسطحات', 'مجموع مساحات كل الأدوار. يُحسب تلقائيًا: الدور الأرضي × عدد الأدوار.'],
  ['الوحدات والمواقف', 'عدد الشقق أو الوحدات، وعدد المواقف داخل أرضك.'],
  ['معلومات إضافية', 'متوسط مساحة الوحدة، ومنسوب الدور الأرضي فوق الرصيف، والفناء. اختيارية، لكنها تحسم بنودًا تبقى «يحتاج تفسير» بدونها.'],
]

const COLORS: [string, string, string][] = [
  ['ok', 'متوافق', 'مشروعك يحقق الاشتراط الأشد بين الأدلة السارية.'],
  ['bad', 'مخالف', 'مشروعك لا يحقق الاشتراط، ويظهر بكم يزيد أو ينقص.'],
  ['warn', 'يحتاج تفسير', 'الاشتراط مشروط أو ينقصه رقم، فلا يحكم عليه الوكيل وحده.'],
  ['ref', 'تعارض محال', 'دليلان لا يمكن الالتزام بهما معًا. الوكيل لا يحسمه، بل يحيله للجهة المختصة.'],
]

function SetbackDiagram() {
  // 20 x 25 m parcel, street at the bottom; 1 m = 8 px
  const k = 8, W = 20 * k, H = 25 * k, x0 = 40, y0 = 14
  const f = 6 * k, r = 2 * k, s = 2 * k
  return (
    <svg className="o-help-svg" viewBox={`0 0 ${W + 80} ${H + 60}`} role="img"
      aria-label="أرض 20 في 25 مترًا والشارع جنوبها: ارتداد أمامي 6 م وخلفي 2 م وجانبي 2 م، والمتبقي 16 في 17 مترًا">
      <rect x={x0} y={y0} width={W} height={H} className="lot" />
      <rect x={x0 + s} y={y0 + r} width={W - 2 * s} height={H - f - r} className="build" />
      <text x={x0 + W / 2} y={y0 + r + (H - f - r) / 2} className="big">16 × 17 م</text>
      <text x={x0 + W / 2} y={y0 + r + (H - f - r) / 2 + 18} className="sm">272 م²</text>
      <text x={x0 + W / 2} y={y0 + r / 2 + 4} className="sm">خلفي 2</text>
      <text x={x0 + W / 2} y={y0 + H - f / 2 + 4} className="sm">أمامي 6</text>
      <text x={x0 + s / 2} y={y0 + H / 2} className="sm v" transform={`rotate(-90 ${x0 + s / 2} ${y0 + H / 2})`}>جانبي 2</text>
      <text x={x0 + W - s / 2} y={y0 + H / 2} className="sm v" transform={`rotate(90 ${x0 + W - s / 2} ${y0 + H / 2})`}>جانبي 2</text>
      <text x={x0 + W / 2} y={y0 - 2} className="dim">20 م</text>
      <text x={x0 + W + 18} y={y0 + H / 2} className="dim">25 م</text>
      <rect x={x0 - 20} y={y0 + H + 10} width={W + 40} height={26} className="street" />
      <text x={x0 + W / 2} y={y0 + H + 28} className="sm st">الشارع (جنوب)</text>
    </svg>
  )
}

export default function HelpPage() {
  const { hash } = useLocation()
  useEffect(() => {
    if (!hash) return
    const t = setTimeout(() => document.getElementById(hash.slice(1))?.scrollIntoView({ block: 'start' }), 50)
    return () => clearTimeout(t)
  }, [hash])

  return (
    <div className="o-page">
      <header className="o-top"><h1 className="o-crumb">دليل المستخدم</h1></header>
      <div className="o-page-body o-guide">
        <nav className="o-guide-toc" aria-label="محتويات الدليل">
          <b>المحتويات</b>
          <ol>{SECTIONS.map(([id, t]) => <li key={id}><a href={`#${id}`}>{t}</a></li>)}</ol>
        </nav>

        <div className="o-guide-body">
          <section id="start" className="o-card o-pad">
            <h2 className="o-h2">ابدأ: حدّد أرضك</h2>
            <ul className="o-guide-list">
              <li><b>ارسمها:</b> من «حلّل أرضك» اضغط «✎ ارسم القطعة»، ثم اضغط على أركان الأرض واحدًا تلو الآخر، ثم «إنهاء الرسم».</li>
              <li><b>ابحث أولًا:</b> اكتب اسم الحي في البحث، أو افتح «استكشف الخريطة» لتتجول بالشاشة كاملة ثم «حلّل هذه القطعة».</li>
              <li><b>أطوال الأضلاع</b> تظهر على الخريطة وأنت ترسم، ومقاس القطعة يظهر في الأعلى.</li>
            </ul>
            <p className="o-muted o-small">أو جرّب مثالًا جاهزًا:</p>
            <div className="o-help-ex">
              {EXAMPLES.map((e) => (
                <Link key={e.id} to={`/analyze?example=${e.id}`} className="o-help-card">
                  <b>{e.title}</b><span className="o-muted o-small">{e.sub}</span>
                  <span className={`o-chip ${e.chip.cls}`}><i aria-hidden="true" />{e.chip.label}</span>
                </Link>
              ))}
            </div>
          </section>

          <section id="project-data" className="o-card o-pad">
            <h2 className="o-h2">بيانات مشروعك</h2>
            <p className="o-muted">تصف المبنى الذي تنوي بناءه، والوكيل يقارنه بالاشتراطات. الأرقام الباهتة في الخانات أمثلة وليست أنظمة.
              إن كان عندك مخطط من المهندس فخذ الأرقام منه.</p>
            <dl className="o-guide-dl">
              {FIELDS.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}
            </dl>
            <h3 className="o-h3">مثال: كيف تُحسب المساحتان تلقائيًا</h3>
            <div className="o-guide-ex">
              <SetbackDiagram />
              <ol className="o-guide-steps">
                <li>أرض 20 × 25 م، والشارع جنوبها.</li>
                <li>الارتدادات: أمامي 6، خلفي 2، جانبي 2 من كل جهة.</li>
                <li>عرض المبنى: 20 − 2 − 2 = <b>16 م</b></li>
                <li>عمقه: 25 − 6 − 2 = <b>17 م</b></li>
                <li>الدور الأرضي: 16 × 17 = <b>272 م²</b></li>
                <li>ثلاثة أدوار: 272 × 3 = <b>816 م²</b></li>
              </ol>
            </div>
            <p className="o-muted o-small">الرقم المحسوب تقدير لأكبر مساحة ممكنة، ويظهر بجانبه «محسوب تلقائيًا». إن كتبت رقمك يصير «أدخلته بنفسك»،
              وتقدر ترجع للحساب التلقائي بضغطة. إذا كان شكل الأرض غير منتظم يُكتب «تقريبي».</p>
          </section>

          <section id="results" className="o-card o-pad">
            <h2 className="o-h2">اقرأ النتائج</h2>
            <div className="o-guide-colors">
              {COLORS.map(([c, t, d]) => (
                <div key={c}><span className={`o-chip ${c}`}><i aria-hidden="true" />{t}</span><span className="o-muted o-small">{d}</span></div>
              ))}
            </div>
            <ul className="o-guide-list">
              <li><b>أهم الأرقام لقطعتك:</b> أقصى ارتفاع وأدوار، ونسبة البناء، والارتدادات، والمواقف. كل رقم هو الأشد ومعه مصدره، و«—» يعني لا يوجد رقم موثّق.</li>
              <li><b>المصدر:</b> اضغط على اسم الدليل في أي بند لترى نص المادة كما ورد في الدليل، ولماذا خرجت النتيجة.</li>
              <li><b>سجل التدقيق:</b> خطوات الوكيل بالترتيب، من زر «سجل التدقيق» بعد انتهاء التحليل.</li>
            </ul>
          </section>

          <section id="whatif" className="o-card o-pad">
            <h2 className="o-h2">ماذا لو؟ والغلاف ثلاثي الأبعاد</h2>
            <ul className="o-guide-list">
              <li><b>ماذا لو؟</b> حرّك الأدوار أو الارتفاع أو الارتدادات وشاهد أثرها فورًا. إذا أعجبك البديل اضغط «اعتمد البديل» ليُعاد التحليل به.</li>
              <li><b>الغلاف ثلاثي الأبعاد:</b> الحجم الأقصى المسموح لكل دليل على أرضك، وتقدر تخفي أي دليل أو تميل الخريطة لتراه بزاوية.</li>
            </ul>
          </section>

          <section id="specialist" className="o-card o-pad">
            <h2 className="o-h2">التواصل مع المختص</h2>
            <ul className="o-guide-list">
              <li><b>من التحليل:</b> اضغط «تواصل مع مختص» عند أي تعارض أو بند يحتاج تفسيرًا، فتصلك رسالة جاهزة فيها حكم كل دليل بمادته وصفحته.</li>
              <li><b>سؤال مباشر:</b> من صفحة «<Link className="link" to="/specialist">التواصل مع المختص</Link>» اضغط «✎ اكتب سؤالًا لمختص» بدون تحليل.</li>
              <li>انسخ النص أو احفظه PDF وأرسله بنفسك عبر بلدي أو دعم الأمانة (940). احفظه في القائمة لتتابع حالته: جاهز للإرسال، أرسلته، تم الرد.</li>
            </ul>
          </section>

          <section id="saved" className="o-card o-pad">
            <h2 className="o-h2">تحليلاتي والتقرير</h2>
            <ul className="o-guide-list">
              <li><b>☆ احفظ في تحليلاتي</b> بعد انتهاء التحليل، وتجده في «<Link className="link" to="/my">تحليلاتي</Link>» لتفتحه لاحقًا على آخر نسخ الأدلة.</li>
              <li><b>التقرير:</b> «افتح التقرير» يعرض تقريرًا عربيًا موحدًا موثقًا بالمصادر، وتصدّره PDF.</li>
            </ul>
          </section>

          <section id="library" className="o-card o-pad">
            <h2 className="o-h2">مكتبة الأدلة وسجل التعارضات</h2>
            <ul className="o-guide-list">
              <li><b><Link className="link" to="/guides">مكتبة الأدلة</Link>:</b> كل الأدلة مرتبة حسب الجهة المصدرة، بإصداراتها وروابطها الرسمية، مع البحث داخل نصوصها.</li>
              <li><b><Link className="link" to="/conflicts">سجل التعارضات</Link>:</b> الاختلافات المرصودة بين الأدلة: ما يُحل بالأشد، وما يحتاج تفسيرًا، وما هو تعارض حقيقي محال.</li>
            </ul>
          </section>

          <section id="ask" className="o-card o-pad">
            <h2 className="o-h2">اسأل البوصلة</h2>
            <p>اسأل بكلامك عن أي اشتراط، والرد من نصوص الأدلة موثّق بالمادة والصفحة. من «<Link className="link" to="/ask">اسأل البوصلة</Link>» في القائمة.</p>
          </section>

          <section id="privacy" className="o-card o-pad">
            <h2 className="o-h2">الخصوصية</h2>
            <ul className="o-guide-list">
              <li>لا حسابات، ولا يحفظ الخادم أي بيانات لك.</li>
              <li>«تحليلاتي» و«التواصل مع المختص» محفوظة في متصفحك فقط، وتمسحها من «<Link className="link" to="/settings">الإعدادات والخصوصية</Link>».</li>
              <li>المنصة لا ترسل شيئًا نيابة عنك، والتقرير استرشادي لا يغني عن قرار الجهة المختصة.</li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  )
}
