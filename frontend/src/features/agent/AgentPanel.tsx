import type { ReactNode } from 'react'
import { RUNNING, fmt, type Step } from './model'

export type Phase = 'idle' | 'running' | 'done' | 'error'

interface Props {
  phase: Phase
  steps: Step[]
  /** the short list shown once the run is over */
  summary: Step[]
  /** how many steps are shown as finished (revealed one by one from the real answers) */
  revealed: number
  seconds: number
  error: string | null
  canReport: boolean
  onReport: () => void
  onAudit: () => void
  /** shown while nothing has been analysed yet */
  idle: ReactNode
}

const ICON = { done: '✓', warn: '!', wait: '' }

/** The agent at work: each step turns done only once the real API answer behind it has arrived. */
export default function AgentPanel({ phase, steps, summary, revealed, seconds, error, canReport, onReport, onAudit, idle }: Props) {
  const time = `${fmt(seconds, 1)} ث`
  const head = phase === 'running' ? { dot: 'run', title: 'الوكيل يعمل الآن', time }
    : phase === 'done' ? { dot: 'ok', title: 'انتهى التحليل', time: `في ${time}` }
    : phase === 'error' ? { dot: 'bad', title: 'تعذر إكمال التحليل', time: '' }
    : { dot: 'idle', title: 'الوكيل جاهز', time: '' }

  return (
    <section className="o-card o-agent-card" aria-labelledby="agent-title" aria-live="polite">
      <header className="o-agent-hd">
        <span className={`o-dot ${head.dot}`} aria-hidden="true" />
        <b id="agent-title">{head.title}</b>
        {head.time && <span className="o-muted o-agent-time">{head.time}</span>}
      </header>
      {phase === 'idle' ? <div className="o-steps">{idle}</div> : phase === 'done' ? (
        <ol className="o-steps">
          {summary.map((s) => (
            <li key={s.key} className={`o-st ${s.state}`}>
              <span className="o-st-ic" aria-hidden="true">{ICON[s.state] || '·'}</span>
              <div className="o-st-body"><b>{s.title}</b>{s.subs.map((t, k) => <div key={k} className="o-st-sub">{t}</div>)}</div>
            </li>
          ))}
        </ol>
      ) : (
        <ol className="o-steps">
          {steps.map((s, i) => {
            const shown = i < revealed
            const current = !shown && i === revealed && phase === 'running'
            const cls = shown ? s.state : current ? 'run' : 'wait'
            return (
              <li key={s.key} className={`o-st ${cls}`}>
                <span className="o-st-ic" aria-hidden="true">{shown ? ICON[s.state] || fmt(i + 1) : fmt(i + 1)}</span>
                <div className="o-st-body">
                  <b>{shown ? s.title : current ? `${RUNNING[s.key]}…` : RUNNING[s.key]}</b>
                  {!shown && s.key === 'refer' && <div className="o-st-sub">لا أحسم أي تعارض بنفسي</div>}
                  {shown && s.subs.map((t, k) => <div key={k} className="o-st-sub">{t}</div>)}
                  {current && <div className="o-bar" aria-hidden="true"><i /></div>}
                </div>
              </li>
            )
          })}
        </ol>
      )}
      {error && <div className="alert bad o-agent-err" role="alert">{error}</div>}
      {phase === 'done' && (
        <div className="o-agent-actions">
          <button type="button" className="o-btn o-grow" onClick={onReport} disabled={!canReport}
            title={canReport ? undefined : 'أدخل بيانات مشروعك ليُبنى التقرير'}>افتح التقرير</button>
          <button type="button" className="o-btn ghost" onClick={onAudit}>سجل التدقيق</button>
        </div>
      )}
    </section>
  )
}
