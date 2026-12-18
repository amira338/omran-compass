/**
 * «اسأل البوصلة» as a floating button and a side panel that opens on the left (the page is RTL).
 * Mount it once in the layout. `context` narrows the questions to the guides of what is on screen
 * (the current guide, or the guides that apply to the current parcel): only guide ids are sent, never the
 * parcel, its location or the project.
 */
import { useEffect, useRef, useState } from 'react'
import { Composer, DISCLAIMER, Messages, Suggestions, useAskChat } from './AskChat'
import type { AskContext } from './types'

export default function AskPanel({ context = null }: { context?: AskContext | null }) {
  const [open, setOpen] = useState(false)
  const { turns, busy, send, clear } = useAskChat()
  const opener = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  const close = () => { setOpen(false); opener.current?.focus() }
  const scopeFirst = context?.guideIds.length ? context.guideIds : null

  return (
    <>
      {!open && (
        <button ref={opener} type="button" onClick={() => setOpen(true)} aria-label="اسأل البوصلة"
          className="fixed bottom-5 left-5 z-[60] flex cursor-pointer items-center gap-2 rounded-full border-0 bg-[var(--primary)] py-2.5 pe-4 ps-3 font-[inherit] text-[.9rem] font-semibold text-[color:var(--primary-ink)] shadow-[0_6px_24px_rgba(0,0,0,.18)] transition-transform hover:-translate-y-0.5">
          <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" />
          </svg>
          اسأل البوصلة
        </button>
      )}

      {open && (
        <>
          <div className="fixed inset-0 z-[60] bg-black/25 sm:hidden" onClick={close} aria-hidden="true" />
          <aside role="dialog" aria-label="اسأل البوصلة" dir="rtl"
            className="fixed bottom-0 left-0 top-0 z-[61] flex w-full flex-col border-e border-[color:var(--line)] bg-[var(--bg)] shadow-[8px_0_32px_rgba(0,0,0,.16)] sm:w-[420px]">
            <header className="flex items-center gap-2 border-b border-[color:var(--line)] bg-[var(--surface)] px-4 py-3">
              <div className="min-w-0 flex-1">
                <h2 className="m-0 text-[1rem] font-bold text-[color:var(--ink)]">اسأل البوصلة</h2>
                {context?.guideIds.length ? (
                  <p className="m-0 truncate text-[.74rem] text-[color:var(--ink-3)]">السياق: {context.label}</p>
                ) : null}
              </div>
              {turns.length > 0 && (
                <button type="button" onClick={clear}
                  className="font-[inherit] cursor-pointer rounded-md border border-[color:var(--line)] bg-transparent px-2 py-1 text-[.74rem] text-[color:var(--ink-2)] hover:border-[color:var(--primary)]">
                  محادثة جديدة
                </button>
              )}
              <button type="button" onClick={close} aria-label="إغلاق"
                className="grid h-8 w-8 cursor-pointer place-items-center rounded-md border-0 bg-transparent text-[color:var(--ink-2)] hover:bg-[var(--surface-2)]">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                  <path d="M6 6l12 12M18 6L6 18" />
                </svg>
              </button>
            </header>

            <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
              {turns.length === 0 ? (
                <div className="space-y-3">
                  <p className="m-0 text-[.88rem] text-[color:var(--ink-2)]">
                    أجيب من الأدلة الرسمية فقط، وكل إجابة موثقة بالدليل والمادة والصفحة.
                  </p>
                  <Suggestions onPick={(q) => send(q, scopeFirst)} />
                </div>
              ) : (
                <Messages turns={turns} busy={busy} onRetry={(q) => send(q, scopeFirst)} compact />
              )}
            </div>

            <div className="border-t border-[color:var(--line)] bg-[var(--bg)] px-3 pb-3 pt-2">
              <Composer onSend={send} busy={busy} context={context} autoFocus />
              <p className="m-0 mt-1.5 text-center text-[.68rem] text-[color:var(--ink-3)]">{DISCLAIMER}</p>
            </div>
          </aside>
        </>
      )}
    </>
  )
}
