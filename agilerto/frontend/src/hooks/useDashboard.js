import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchDashboard } from '../api'

// Loads the dashboard for a location, re-checks every minute, and keeps a "now" clock
// (corrected to the server's clock) so "updated 4 min ago" stays right.
export function useDashboard(location) {
  const [state, setState] = useState(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [now, setNow] = useState(Date.now())
  const offset = useRef(0)
  const { lat, lng } = location

  useEffect(() => {
    const ctrl = new AbortController()
    fetchDashboard({ lat, lng }, ctrl.signal)
      .then(({ data, fromCache, savedAt }) => {
        if (ctrl.signal.aborted) return
        if (!fromCache) offset.current = Date.parse(data.server_time) - Date.now()
        setState({ lat, lng, status: 'ready', data, fromCache, savedAt: savedAt ?? null })
      })
      .catch((err) => {
        if (!ctrl.signal.aborted && err.name !== 'AbortError') {
          setState({ lat, lng, status: 'error', data: null, fromCache: false, savedAt: null })
        }
      })
    return () => ctrl.abort()
  }, [lat, lng, reloadKey])

  useEffect(() => {
    const poll = setInterval(() => setReloadKey((k) => k + 1), 60_000)
    const tick = setInterval(() => setNow(Date.now()), 20_000)
    const reconnect = () => setReloadKey((k) => k + 1)
    window.addEventListener('online', reconnect)
    window.addEventListener('offline', reconnect)
    return () => {
      clearInterval(poll)
      clearInterval(tick)
      window.removeEventListener('online', reconnect)
      window.removeEventListener('offline', reconnect)
    }
  }, [])

  const reload = useCallback(() => setReloadKey((k) => k + 1), [])
  const current = state?.lat === lat && state?.lng === lng
    ? state
    : { status: 'loading', data: null, fromCache: false, savedAt: null }
  return { ...current, nowMs: now + offset.current, reload }
}
