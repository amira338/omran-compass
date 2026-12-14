import { useEffect, useRef, useState } from 'react'
import { runWhatIf, type WhatIfRequest, type WhatIfResponse } from '../../api/whatif'

export const DEBOUNCE_MS = 300

/** Re-runs the what-if comparison ~300 ms after the last change; older answers are dropped. */
export function useWhatIf(request: WhatIfRequest | null) {
  const [result, setResult] = useState<WhatIfResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const key = request ? JSON.stringify(request) : null
  const latest = useRef(request)
  latest.current = request

  useEffect(() => {
    if (!key || !latest.current) { setResult(null); setError(null); setLoading(false); return }
    const ctrl = new AbortController()
    setLoading(true)
    const timer = setTimeout(() => {
      runWhatIf(latest.current!, ctrl.signal)
        .then((r) => { setResult(r); setError(null) })
        .catch((e: unknown) => { if (!ctrl.signal.aborted) setError(e instanceof Error ? e.message : String(e)) })
        .finally(() => { if (!ctrl.signal.aborted) setLoading(false) })
    }, DEBOUNCE_MS)
    return () => { clearTimeout(timer); ctrl.abort() }
  }, [key])

  return { result, error, loading }
}
