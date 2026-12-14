export interface Health {
  status: 'ok'
  llm_provider: string
  /** false when no API key / Ollama is not running: analysis still works, only AI text is missing */
  llm_available: boolean
}

const BASE: string = import.meta.env.VITE_API_URL ?? ''

export async function getHealth(): Promise<Health> {
  const res = await fetch(`${BASE}/api/health`)
  if (!res.ok) throw new Error(`تعذر الاتصال بالخادم (HTTP ${res.status})`)
  return res.json() as Promise<Health>
}
