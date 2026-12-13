const BASE = import.meta.env.VITE_API_URL ?? ''

async function req(path, opts = {}) {
  const res = await fetch(`${BASE}/api${path}`, { headers: { 'Content-Type': 'application/json' }, ...opts })
  if (!res.ok) {
    const text = await res.text()
    let msg = text
    try { msg = JSON.parse(text).detail ?? text } catch { /* plain text */ }
    throw new Error(typeof msg === 'string' && msg ? msg : `تعذر الاتصال بالخادم (HTTP ${res.status})`)
  }
  return res.json()
}

export const analyze = (body) => req('/analyze', { method: 'POST', body: JSON.stringify(body) })
export const listGuides = () => req('/guides')
export const addGuide = (g) => req('/guides', { method: 'POST', body: JSON.stringify(g) })
export const getEnvelope = (body) => req('/envelope', { method: 'POST', body: JSON.stringify(body) })
export const searchDistricts = (q) => req(`/districts?q=${encodeURIComponent(q)}`)
