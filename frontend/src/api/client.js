const BASE = import.meta.env.VITE_API_URL ?? ''

async function req(path, opts = {}) {
  const res = await fetch(`${BASE}/api${path}`, { headers: { 'Content-Type': 'application/json' }, ...opts })
  if (!res.ok) throw new Error((await res.text()) || `تعذر الاتصال بالخادم (HTTP ${res.status})`)
  return res.json()
}

export const analyze = (body) => req('/analyze', { method: 'POST', body: JSON.stringify(body) })
export const listGuides = () => req('/guides')
export const addGuide = (g) => req('/guides', { method: 'POST', body: JSON.stringify(g) })
export const getEnvelope = (body) => req('/envelope', { method: 'POST', body: JSON.stringify(body) })
