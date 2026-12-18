/** POST /api/ask. Nothing is stored: the page keeps the conversation in memory and sends the user's last
 * questions with each request, so a follow-up («وللتجاري؟») keeps its subject. */
import type { AskResponse } from './types'

const BASE: string = import.meta.env.VITE_API_URL ?? ''

export const MAX_QUESTION = 500

export async function askCompass(question: string, scopeGuideIds: string[] | null, previousQuestions: string[],
  signal?: AbortSignal): Promise<AskResponse> {
  const res = await fetch(`${BASE}/api/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question,
      scope_guide_ids: scopeGuideIds && scopeGuideIds.length ? scopeGuideIds : null,
      history: previousQuestions.slice(-3).map((text) => ({ role: 'user', text })),
    }),
    signal,
  })
  if (res.ok) return res.json()
  if (res.status === 404) {
    // the API process runs code from before /api/ask existed
    throw new Error('خدمة «اسأل البوصلة» غير مفعّلة في الخادم الذي يعمل الآن. أعيدي تشغيل المنصة (start.ps1) ثم حدّثي الصفحة.')
  }
  let msg = `تعذر الاتصال بالخادم (HTTP ${res.status})`
  try {
    const b = await res.json()
    if (typeof b?.detail === 'string') msg = b.detail
  } catch { /* not JSON */ }
  throw new Error(msg)
}

export interface GuideOption { id: string; title: string }

/** Guides for the scope menu: current versions. A guide is left out once a *verified* newer version replaces
 * it (an older verified version stays while its successor is only collected, as in the search). */
export async function guideOptions(): Promise<GuideOption[]> {
  const res = await fetch(`${BASE}/api/guides`)
  if (!res.ok) return []
  const all: { guide_id: string; name: string; short_name?: string | null; supersedes?: string | null; status?: string }[] =
    await res.json()
  const replaced = new Set(all.filter((g) => g.status === 'verified').map((g) => g.supersedes).filter(Boolean))
  return all
    .filter((g) => g.status !== 'unavailable' && !replaced.has(g.guide_id))
    .map((g) => ({ id: g.guide_id, title: g.short_name || g.name }))
    .sort((a, b) => a.title.localeCompare(b.title, 'ar'))
}
