import { useState } from 'react'
import { Link } from 'react-router-dom'
import { FOLLOW_UP, KIND, dateAr, specialist, useLocal, type FollowUp, type SpecialistItem } from '../features/local/store'
import { CHANNELS } from '../features/specialist/message'
import DirectQuestionDrawer from '../features/specialist/DirectQuestionDrawer'

const n = (x: number) => x.toLocaleString('ar-SA-u-nu-latn')

export default function SpecialistPage() {
  const items = useLocal(() => specialist.list())
  const [open, setOpen] = useState<string | null>(null)
  const [writing, setWriting] = useState(false)
  const count = (s: FollowUp) => items.filter((i) => i.status === s).length

  return (
    <div className="o-page">
      <header className="o-top">
        <h1 className="o-crumb">التواصل مع المختص</h1>
        <button type="button" className="o-btn o-push" onClick={() => setWriting(true)}>✎ اكتب سؤالًا لمختص</button>
      </header>
      <div className="o-page-body">
        <p className="o-lock">🔒 محفوظة في متصفحك فقط، لا يراها أحد غيرك ولا نرسل شيئًا نيابة عنك. تمسحها من «الإعدادات والخصوصية».</p>
        <div className="o-split">
          <section className="o-card o-tbl-card">
            {items.length === 0 ? (
              <div className="o-empty">
                <b>لا توجد رسائل محفوظة بعد</b>
                <p className="o-muted">اكتب سؤالك لمختص مباشرة، ونجهز لك رسالة تنسخها وترسلها بنفسك.</p>
                <button type="button" className="o-btn" onClick={() => setWriting(true)}>✎ اكتب سؤالًا لمختص</button>
                <p className="o-muted o-small">أو حلّل أرضك أولًا، ثم اضغط «تواصل مع مختص» عند أي تعارض أو بند يحتاج تفسيرًا لتصلك رسالة مبنية من النتيجة.
                  {' '}<Link className="link" to="/analyze">حلّل أرضك ←</Link></p>
              </div>
            ) : (
              <table className="o-tbl">
                <thead><tr><th>البند</th><th>النوع</th><th>الجهة المختصة</th><th>آخر حالة</th><th>المتابعة</th></tr></thead>
                <tbody>
                  {items.map((it) => <ItemRow key={it.id} it={it} open={open === it.id} onToggle={() => setOpen(open === it.id ? null : it.id)} />)}
                </tbody>
              </table>
            )}
          </section>
          <aside className="o-card o-pad o-side-panel">
            <h2 className="o-h2">الملخص</h2>
            <div className="o-mini-tiles">
              <div><b>{n(items.length)}</b><span>رسالة</span></div>
              <div className="warn"><b>{n(count('ready'))}</b><span>جاهز للإرسال</span></div>
              <div className="ref"><b>{n(count('sent'))}</b><span>بانتظار الرد</span></div>
              <div className="ok"><b>{n(count('replied'))}</b><span>تم الرد</span></div>
            </div>
            <h3 className="o-h3 o-mt">القنوات الرسمية</h3>
            <ul className="o-channels">
              {CHANNELS.map((c) => <li key={c.href}><a className="link" href={c.href} target="_blank" rel="noreferrer">{c.name} ↗</a></li>)}
            </ul>
          </aside>
        </div>
      </div>
      {writing && <DirectQuestionDrawer onClose={() => setWriting(false)} />}
    </div>
  )
}

function ItemRow({ it, open, onToggle }: { it: SpecialistItem; open: boolean; onToggle: () => void }) {
  const k = KIND[it.kind]
  const [reply, setReply] = useState(it.reply)
  const [copied, setCopied] = useState(false)
  return (
    <>
      <tr className={open ? 'open' : ''}>
        <td><button type="button" className="o-linkbtn o-ink" aria-expanded={open} onClick={onToggle}><b>{it.item}</b></button>
          <div className="o-muted o-small">{it.parcelLabel} · {dateAr(it.createdAt)}</div></td>
        <td><span className={`o-chip ${k.cls}`}><i aria-hidden="true" />{k.label}</span></td>
        <td>{it.authority}</td>
        <td className="o-small">{it.reply ? <span title={it.reply}>{it.reply.length > 40 ? `${it.reply.slice(0, 40)}…` : it.reply}</span>
          : <span className="o-muted">{FOLLOW_UP[it.status]} · {dateAr(it.updatedAt)}</span>}</td>
        <td>
          <select className="o-select" value={it.status} aria-label="المتابعة" onChange={(e) => specialist.update(it.id, { status: e.target.value as FollowUp })}>
            {(Object.keys(FOLLOW_UP) as FollowUp[]).map((s) => <option key={s} value={s}>{FOLLOW_UP[s]}</option>)}
          </select>
        </td>
      </tr>
      {open && (
        <tr className="o-tbl-more"><td colSpan={5}>
          <pre className="o-sp-pre">{it.message}</pre>
          <div className="o-row">
            <button type="button" className="o-btn ghost sm" onClick={() => navigator.clipboard?.writeText(it.message).then(() => setCopied(true))}>
              {copied ? 'نُسخ ✓' : 'انسخ النص'}</button>
            <button type="button" className="o-btn ghost sm danger-ghost" onClick={() => {
              if (window.confirm('حذف هذه الرسالة من متصفحك؟')) specialist.remove(it.id) }}>حذف</button>
          </div>
          <label className="field o-mt">ملاحظة الرد (ما قالته الجهة)
            <textarea rows={3} value={reply} onChange={(e) => setReply(e.target.value)} placeholder="مثال: أفادت الأمانة بأن…" />
          </label>
          <button type="button" className="o-btn sm" disabled={reply === it.reply}
            onClick={() => specialist.update(it.id, { reply, status: reply.trim() ? 'replied' : it.status })}>احفظ الملاحظة</button>
        </td></tr>
      )}
    </>
  )
}
