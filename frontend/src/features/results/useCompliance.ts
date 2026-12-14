import { useCallback, useRef, useState } from 'react'
import { checkProject, type CheckRequest, type CheckResponse } from '../../api/check'

/** Runs the compliance check and remembers which inputs the shown result belongs to,
 * so changed inputs can be re-checked in one click (and later compared, What-if). */
export function useCompliance() {
  const [result, setResult] = useState<CheckResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [checkedKey, setCheckedKey] = useState<string | null>(null)
  const seq = useRef(0)

  const run = useCallback(async (req: CheckRequest) => {
    const id = ++seq.current
    setLoading(true); setError(null)
    try {
      const res = await checkProject(req)
      if (id !== seq.current) return null  // a newer run started meanwhile
      setResult(res); setCheckedKey(keyOf(req))
      return res
    } catch (err) {
      if (id === seq.current) { setResult(null); setError(err instanceof Error ? err.message : String(err)) }
      return null
    } finally {
      if (id === seq.current) setLoading(false)
    }
  }, [])

  const clear = useCallback(() => { seq.current++; setResult(null); setError(null); setCheckedKey(null); setLoading(false) }, [])

  return { result, error, loading, run, clear, checkedKey }
}

export const keyOf = (req: CheckRequest | null) => (req ? JSON.stringify(req) : null)
export type ComplianceState = ReturnType<typeof useCompliance>
