import { useEffect, useRef, useState } from 'react'
import { errorMessage } from './format'

interface FetchState<T> {
  key: string | null
  data: T | null
  error: string | null
}

/**
 * Fetches `fetcher(key)` whenever `key` changes, caching results per key.
 * A stale response for a previous key is aborted, so fast clicking never shows the wrong result.
 * `fetcher` must be a stable function (defined at module level).
 */
export function useCachedFetch<T>(
  key: string | null,
  fetcher: (key: string, signal: AbortSignal) => Promise<T>,
) {
  const cache = useRef(new Map<string, T>())
  const [state, setState] = useState<FetchState<T>>({ key: null, data: null, error: null })

  useEffect(() => {
    if (!key) return
    const hit = cache.current.get(key)
    if (hit !== undefined) {
      setState({ key, data: hit, error: null })
      return
    }
    const controller = new AbortController()
    fetcher(key, controller.signal).then(
      (data) => {
        cache.current.set(key, data)
        setState({ key, data, error: null })
      },
      (error) => {
        if (!controller.signal.aborted) setState({ key, data: null, error: errorMessage(error) })
      },
    )
    return () => controller.abort()
  }, [key, fetcher])

  const current = state.key === key ? state : null
  return {
    data: key ? (current?.data ?? null) : null,
    error: key ? (current?.error ?? null) : null,
    loading: key !== null && !current?.data && !current?.error,
  }
}
