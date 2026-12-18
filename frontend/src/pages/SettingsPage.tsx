import { useState } from 'react'
import { ThemeToggle, type Theme } from '../components/brand'
import { analyses, clearAll, specialist, useLocal } from '../features/local/store'

export default function SettingsPage({ theme, setTheme }: { theme: Theme; setTheme: (t: Theme) => void }) {
  const nA = useLocal(() => analyses.list().length)
  const nS = useLocal(() => specialist.list().length)
  const [cleared, setCleared] = useState(false)
  const clear = () => {
    if (!window.confirm('سيُحذف كل ما حفظته في هذا المتصفح: التحليلات المحفوظة ورسائل التواصل مع المختص. لا يمكن التراجع. متأكد؟')) return
    clearAll(); setCleared(true)
  }
  const n = (x: number) => x.toLocaleString('ar-SA-u-nu-latn')
  return (
    <div className="o-page">
      <header className="o-top"><h1 className="o-crumb">الإعدادات والخصوصية</h1></header>
      <div className="o-page-body o-narrow">
        <section className="o-card o-pad o-set-row">
          <div><h2 className="o-h2">المظهر</h2><p className="o-muted o-small">فاتح أو داكن.</p></div>
          <ThemeToggle theme={theme} onChange={setTheme} />
        </section>
        <section className="o-card o-pad">
          <h2 className="o-h2">بياناتك في هذا المتصفح</h2>
          <p className="o-muted">محفوظ في جهازك فقط: {n(nA)} تحليلًا محفوظًا، و{n(nS)} رسالة للتواصل مع المختص.</p>
          <button type="button" className="o-btn danger" onClick={clear} disabled={nA + nS === 0}>امسح كل البيانات المحلية</button>
          {cleared && <p className="o-note info o-small o-mt">مُسحت البيانات المحلية من هذا المتصفح.</p>}
        </section>
        <section className="o-card o-pad">
          <h2 className="o-h2">الخصوصية</h2>
          <ul className="o-principles">
            <li><b>لا حسابات</b><span className="o-muted">لا تسجيل دخول، ولا نعرف من أنت.</span></li>
            <li><b>لا شيء على الخادم</b><span className="o-muted">القطعة والمشروع يُرسلان للتحليل ثم يُنسيان؛ لا يحفظ الخادم أي بيانات لك.</span></li>
            <li><b>ما تحفظه يبقى عندك</b><span className="o-muted">«تحليلاتي» و«التواصل مع المختص» في ذاكرة هذا المتصفح فقط، وتمسحها من هنا متى شئت.</span></li>
            <li><b>لا نرسل نيابة عنك</b><span className="o-muted">نجهز لك نص الرسالة فقط، وأنت من يرسلها عبر القنوات الرسمية.</span></li>
            <li><b>موقعك لا يذهب لنموذج لغوي خارجي</b><span className="o-muted">تحديد الأدلة والأحكام يتم بقواعد ثابتة على الخادم.</span></li>
          </ul>
        </section>
      </div>
    </div>
  )
}
