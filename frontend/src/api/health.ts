export interface Health {
  status: 'ok'
  llm_provider: string
  /** false when no API key / Ollama is not running: analysis still works, only AI text is missing */
  llm_available: boolean
  /** OFFLINE=true on the server: no request may leave the machine (no external basemap) */
  offline?: boolean
}

const BASE: string = import.meta.env.VITE_API_URL ?? ''

export async function getHealth(): Promise<Health> {
  const res = await fetch(`${BASE}/api/health`)
  if (!res.ok) throw new Error(`تعذر الاتصال بالخادم (HTTP ${res.status})`)
  return res.json() as Promise<Health>
}

let cached: Promise<Health | null> | null = null
/** /api/health once per page load; null when the server cannot be reached */
export function healthOnce(): Promise<Health | null> {
  cached ??= getHealth().catch(() => null)
  return cached
}
