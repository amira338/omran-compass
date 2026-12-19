import { useEffect, useMemo, useState } from 'react'
import { listGuides } from '../../api'
import { specialist } from '../local/store'
import { CHANNELS } from './message'

/* «اكتب سؤالًا لمختص»: a question written directly, without an analysis. The message is put together here,
   in the browser, from what the user typed only; it is copied, printed or kept in this browser. Nothing is sent. */

const AUTHORITIES = ['أمانة منطقة الرياض', 'وزارة البلديات والإسكان (بلدي)', 'الهيئة الملكية لمدينة الرياض', 'غير متأكد'] as const
const TYPES = ['', 'سكني', 'تجاري', 'مختلط']
const RCRC = { name: 'الهيئة الملكية لمدينة الرياض: الموقع الرسمي', href: 'https://www.rcrc.gov.sa/' }

interface GuideOpt { guide_id: string; name: string; version: string; short_name?: string | null; issuing_authority: string }

export default function DirectQuestionDrawer({ onClose }: { onClose: () => void }) {
  const [to, setTo] = useState<string>(AUTHORITIES[0])
  const [subject, setSubject] = useState('')
  const [place, setPlace] = useState('')
  const [type, setType] = useState('')
  const [question, setQuestion] = useState('')
  const [withRef, setWithRef] = useState(false)
  const [guideId, setGuideId] = useState('')
  const [clause, setClause] = useState('')
  const [page, setPage] = useState('')
  const [guides, setGuides] = useState<GuideOpt[] | null>(null)
  const [copied, setCopied] = useState<'idle' | 'ok' | 'fail'>('idle')
  const [saved, setSaved] = useState(false)

  useEffect(() => { if (withRef && !guides) listGuides().then(setGuides).catch(() => setGuides([])) }, [withRef, guides])
  const byAuthority = useMemo(() => {
    const m = new Map<string, GuideOpt[]>()
    for (const g of guides ?? []) m.set(g.issuing_authority, [...(m.get(g.issuing_authority) ?? []), g])
    return [...m.entries()]
  }, [guides])
  const guide = guides?.find((g) => g.guide_id === guideId) ?? null

  const message = useMemo(() => {
    const ref = withRef && guide ? [
      '',
      `المرجع: ${guide.name} (الإصدار ${guide.version})${clause.trim() ? `، ${clause.trim()}` : ''}${page.trim() ? `، ص${page.trim()}` : ''}.`,
    ] : []
    return [
      'السلام عليكم ورحمة الله وبركاته،',
      '',
      ...(to !== 'غير متأكد' ? [`إلى: ${to}`] : []),
      `الموضوع: ${subject.trim() || '…'}`,
      ...(place.trim() ? [`موقع الأرض: ${place.trim()}`] : []),
      ...(type ? [`نوع المشروع: ${type}`] : []),
      '',
      question.trim() || '…',
      ...ref,
      '',
      'شاكرين تعاونكم.',
    ].join('\n')
  }, [to, subject, place, type, question, withRef, guide, clause, page])

  const ready = subject.trim() !== '' && question.trim() !== ''
  useEffect(() => { setSaved(false); setCopied('idle') }, [message])

  const copy = () => navigator.clipboard?.writeText(message).then(() => setCopied('ok'), () => setCopied('fail'))
  const print = () => {
    document.body.classList.add('o-print-msg')
    const done = () => { document.body.classList.remove('o-print-msg'); window.removeEventListener('afterprint', done) }
    window.addEventListener('afterprint', done)
    window.print()
  }
  const save = () => {
    specialist.add({ parcelLabel: place.trim() || 'بدون تحليل', item: subject.trim(), kind: 'direct',
      authority: to === 'غير متأكد' ? 'لم تُحدد' : to, message })
    setSaved(true)
  }
  const channels = to === 'الهيئة الملكية لمدينة الرياض' ? [...CHANNELS, RCRC] : CHANNELS

  return (
    <div className="o-drawer-bg" onClick={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <aside className="o-drawer wide" role="dialog" aria-modal="true" aria-labelledby="dq-title">
        <header className="o-drawer-hd">
          <b id="dq-title">اكتب سؤالًا لمختص</b>
          <button type="button" className="o-x" aria-label="إغلاق" onClick={onClose}>✕</button>
        </header>
        <div className="o-drawer-body">
          <div className="grid-2">
            <label className="field">الجهة
              <select value={to} onChange={(e) => setTo(e.target.value)}>
                {AUTHORITIES.map((a) => <option key={a} value={a}>{a}</option>)}
              </select>
            </label>
            <label className="field"><span>نوع المشروع <span className="o-muted">(اختياري)</span></span>
              <select value={type} onChange={(e) => setType(e.target.value)}>
                {TYPES.map((t) => <option key={t} value={t}>{t || 'غير محدد'}</option>)}
              </select>
            </label>
          </div>
          <label className="field">الموضوع
            <input required value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="مثال: الارتداد الجانبي لأرض على شارعين" />
          </label>
          <label className="field"><span>موقع الأرض <span className="o-muted">(اختياري)</span></span>
            <input value={place} onChange={(e) => setPlace(e.target.value)} placeholder="مثال: حي الملقا، مخطط 3540، قطعة 12" />
          </label>
          <label className="field">سؤالك
            <textarea required rows={4} value={question} onChange={(e) => setQuestion(e.target.value)}
              placeholder="مثال: ما الارتداد الجانبي المطلوب لأرض سكنية مساحتها 600 م² على شارع عرضه 15 م؟" />
          </label>

          <label className="o-check"><input type="checkbox" checked={withRef} onChange={(e) => setWithRef(e.target.checked)} />
            أرفق مرجعًا من مكتبة الأدلة</label>
          {withRef && (
            <div className="o-ref-box">
              <label className="field">الدليل
                <select value={guideId} onChange={(e) => setGuideId(e.target.value)} disabled={!guides}>
                  <option value="">{guides ? 'اختر دليلًا' : 'جاري التحميل…'}</option>
                  {byAuthority.map(([auth, list]) => (
                    <optgroup key={auth} label={auth}>
                      {list.map((g) => <option key={g.guide_id} value={g.guide_id}>{g.short_name ?? g.name} · {g.version}</option>)}
                    </optgroup>
                  ))}
                </select>
              </label>
              <div className="grid-2">
                <label className="field"><span>المادة أو البند <span className="o-muted">(اختياري)</span></span>
                  <input value={clause} onChange={(e) => setClause(e.target.value)} placeholder="مثال: البند 2-4 فقرة 4" /></label>
                <label className="field"><span>الصفحة <span className="o-muted">(اختياري)</span></span>
                  <input value={page} inputMode="numeric" dir="ltr" onChange={(e) => setPage(e.target.value)} placeholder="مثال: 21" /></label>
              </div>
            </div>
          )}

          <h3 className="o-h3 o-mt">الرسالة الجاهزة</h3>
          <pre className="o-sp-pre o-preview" aria-live="polite">{message}</pre>
          <div className="o-row">
            <button type="button" className="o-btn" onClick={copy} disabled={!ready}>{copied === 'ok' ? 'نُسخ ✓' : copied === 'fail' ? 'تعذر النسخ' : 'انسخ النص'}</button>
            <button type="button" className="o-btn ghost" onClick={print} disabled={!ready}>PDF</button>
            <button type="button" className="o-btn ghost" onClick={save} disabled={!ready || saved}>{saved ? 'حُفظ ✓' : '☆ احفظ في القائمة'}</button>
          </div>
          {!ready && <p className="o-muted o-small">اكتب الموضوع والسؤال لتجهز الرسالة.</p>}
          {saved && <p className="o-note info o-small">حُفظ في متصفحك فقط، وتجده في الجدول.</p>}

          <h3 className="o-h3 o-mt">أرسله بنفسك عبر القنوات الرسمية</h3>
          <ul className="o-channels">
            {channels.map((c) => <li key={c.href}><a className="link" href={c.href} target="_blank" rel="noreferrer">{c.name} ↗</a></li>)}
          </ul>
          <p className="o-lock o-small">🔒 لا نحفظ شيئًا على الخادم ولا نرسل شيئًا نيابة عنك.</p>
        </div>
      </aside>
      <pre className="o-msg-print" aria-hidden="true">{message}</pre>
    </div>
  )
}
