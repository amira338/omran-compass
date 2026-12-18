import { useState } from 'react'
import { Link } from 'react-router-dom'
import { KIND, specialist } from '../local/store'
import { CHANNELS, type SpecialistDraft } from './message'

/** The prepared message: editable, copied or printed by the user, never sent by us. */
export default function SpecialistDrawer({ draft, onClose }: { draft: SpecialistDraft; onClose: () => void }) {
  const [text, setText] = useState(draft.message)
  const [copied, setCopied] = useState<'idle' | 'ok' | 'fail'>('idle')
  const [saved, setSaved] = useState(false)
  const k = KIND[draft.kind]

  const copy = () => navigator.clipboard?.writeText(text).then(() => setCopied('ok'), () => setCopied('fail'))
  const print = () => {
    document.body.classList.add('o-print-msg')
    const done = () => { document.body.classList.remove('o-print-msg'); window.removeEventListener('afterprint', done) }
    window.addEventListener('afterprint', done)
    window.print()
  }
  const save = () => {
    specialist.add({ parcelLabel: draft.parcelLabel, item: draft.item, kind: draft.kind, authority: draft.authority, message: text })
    setSaved(true)
  }

  return (
    <div className="o-drawer-bg" onClick={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <aside className="o-drawer wide" role="dialog" aria-modal="true" aria-labelledby="sp-title">
        <header className="o-drawer-hd">
          <b id="sp-title">تواصل مع مختص</b>
          <button type="button" className="o-x" aria-label="إغلاق" onClick={onClose}>✕</button>
        </header>
        <div className="o-drawer-body">
          <div className="o-sp-meta">
            <span className={`o-chip ${k.cls}`}><i aria-hidden="true" />{k.label}</span>
            <b>{draft.item}</b>
            <span className="o-muted o-small">الجهة المختصة: <b className="o-ink">{draft.authority}</b></span>
          </div>
          <label className="field">نص الرسالة (تقدر تعدّله)
            <textarea className="o-sp-text" rows={16} value={text} onChange={(e) => { setText(e.target.value); setSaved(false) }} />
          </label>
          <div className="o-row">
            <button type="button" className="o-btn" onClick={copy}>{copied === 'ok' ? 'نُسخ ✓' : copied === 'fail' ? 'تعذر النسخ' : 'انسخ النص'}</button>
            <button type="button" className="o-btn ghost" onClick={print}>PDF</button>
            <button type="button" className="o-btn ghost" onClick={save} disabled={saved}>{saved ? 'حُفظ ✓' : '☆ احفظه في «التواصل مع المختص»'}</button>
          </div>
          {saved && <p className="o-note info o-small">حُفظ في متصفحك فقط. تتابع حالته من <Link className="link" to="/specialist" onClick={onClose}>التواصل مع المختص</Link>.</p>}

          <h3 className="o-h3 o-mt">أرسله بنفسك عبر القنوات الرسمية</h3>
          <ul className="o-channels">
            {CHANNELS.map((c) => <li key={c.href}><a className="link" href={c.href} target="_blank" rel="noreferrer">{c.name} ↗</a></li>)}
            <li>الجهة المختصة بهذا البند: <b>{draft.authority}</b></li>
          </ul>
          <p className="o-lock o-small">🔒 لا نحفظ شيئًا على الخادم ولا نرسل شيئًا نيابة عنك.</p>
        </div>
      </aside>
      <pre className="o-msg-print" aria-hidden="true">{text}</pre>
    </div>
  )
}
