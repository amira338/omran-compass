import { Link } from 'react-router-dom'

/** /ask until the chat is ready (it is built in features/ask/ by another piece of work). */
export default function AskPlaceholder() {
  return (
    <div className="o-page">
      <header className="o-top"><h1 className="o-crumb">اسأل البوصلة</h1></header>
      <div className="o-page-body o-narrow">
        <section className="o-card o-pad o-soon">
          <span className="o-chip plain">قريبًا</span>
          <h2 className="o-h2">قريبًا: اسأل الأدلة بكلامك، والرد موثّق بالمادة والصفحة</h2>
          <p className="o-muted">إلى أن يجهز، تقدر تحلل أرضك وتشوف كل اشتراط بمصدره، أو تبحث في نصوص الأدلة من مكتبة الأدلة.</p>
          <div className="o-row">
            <Link to="/analyze" className="o-btn">حلّل أرضك ←</Link>
            <Link to="/guides" className="o-btn ghost">مكتبة الأدلة</Link>
          </div>
        </section>
      </div>
    </div>
  )
}
