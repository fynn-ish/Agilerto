import { useEffect, useState } from 'react'
import { fetchFacilities } from '../api'

const LOADING = { status: 'loading', facilities: [], fromCache: false }

export function useFacilities({ lat, lng }, radius, health) {
  const [result, setResult] = useState(null)
  const key = `${lat},${lng},${radius}`

  useEffect(() => {
    const controller = new AbortController()
    fetchFacilities({ lat, lng, radius }, controller.signal)
      .then(({ data, fromCache, savedAt }) => {
        if (!controller.signal.aborted) {
          setResult({ key, status: 'ready', facilities: data.facilities, fromCache, savedAt })
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ ...LOADING, key, status: 'error' })
      })
    return () => controller.abort()
  }, [health, key, lat, lng, radius])

  return result?.key === key ? result : LOADING
}
