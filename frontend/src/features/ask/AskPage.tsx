/** «اسأل البوصلة»: the full page. Route it at /ask (the router lives in App.tsx). */
import { Composer, DISCLAIMER, Messages, Suggestions, useAskChat } from './AskChat'

export default function AskPage() {
  const { turns, busy, send, clear } = useAskChat()
  const empty = turns.length === 0

  return (
    <div className="mx-auto flex h-[100dvh] min-h-0 w-full max-w-[860px] flex-1 flex-col px-4 pb-4 pt-6 sm:px-6" dir="rtl">
      <header className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h1 className="m-0 text-[1.35rem] font-bold text-[color:var(--ink)]">اسأل البوصلة</h1>
          <p className="m-0 mt-1 text-[.9rem] text-[color:var(--ink-2)]">
            اسأل عن أي اشتراط عمراني، وكل إجابة موثقة باسم الدليل ورقم المادة والصفحة.
          </p>
        </div>
        {!empty && (
          <button type="button" onClick={clear}
            className="font-[inherit] cursor-pointer rounded-lg border border-[color:var(--line)] bg-[var(--surface)] px-3 py-1.5 text-[.8rem] text-[color:var(--ink-2)] hover:border-[color:var(--primary)]">
            محادثة جديدة
          </button>
        )}
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto pb-4">
        {empty ? (
          <div className="flex h-full flex-col items-center justify-center gap-5 py-10 text-center">
            <div className="grid h-14 w-14 place-items-center rounded-2xl bg-[var(--primary-soft)] text-[color:var(--primary)]" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="9" /><path d="M15.5 8.5l-2 5-5 2 2-5z" />
              </svg>
            </div>
            <div>
              <h2 className="m-0 text-[1.05rem] font-semibold text-[color:var(--ink)]">بماذا أساعدك اليوم؟</h2>
              <p className="m-0 mt-1 text-[.85rem] text-[color:var(--ink-3)]">أجيب من الأدلة الرسمية فقط، وإذا لم أجد الجواب أقول ذلك.</p>
            </div>
            <div className="max-w-[640px]"><Suggestions onPick={(q) => send(q, null)} /></div>
          </div>
        ) : (
          <Messages turns={turns} busy={busy} onRetry={(q) => send(q, null)} />
        )}
      </div>

      <Composer onSend={send} busy={busy} autoFocus />
      <p className="m-0 mt-2 text-center text-[.72rem] text-[color:var(--ink-3)]">{DISCLAIMER}</p>
    </div>
  )
}
