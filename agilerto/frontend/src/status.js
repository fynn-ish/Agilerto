import { clock, timeAgo } from './time'

// Combine backend reachability with the server's live-feed status.
export function describeStatus({ status, data, fromCache, savedAt, nowMs }, health) {
  if (status === 'loading' && health !== false) return { tone: 'amber', label: 'Checking', detail: 'Loading conditions…', lastSync: null }
  if (status === 'error' || !data) {
    return { tone: 'amber', label: 'Offline', detail: 'Conditions could not be loaded. Check that the backend is running.', lastSync: null }
  }
  const lastSync = Object.values(data.sources ?? {}).map((source) => source.last_success_at).filter(Boolean).sort().at(-1) ?? null
  if (fromCache) {
    return { tone: 'amber', label: 'Server unreachable', detail: `Showing a copy saved on this device (${clock(savedAt)}).`, lastSync }
  }
  if (health === false) {
    return { tone: 'amber', label: 'Server unreachable', detail: 'The server is unreachable. Showing the last loaded conditions.', lastSync }
  }
  if (data.online) {
    return {
      tone: 'green', label: 'Online', lastSync,
      detail: lastSync ? `Data refreshed ${timeAgo(lastSync, nowMs)}.` : 'No live data downloaded yet. Tap Refresh.',
    }
  }
  return {
    tone: 'amber', label: 'Offline', lastSync,
    detail: lastSync
      ? `Showing data saved ${clock(lastSync)} (${timeAgo(lastSync, nowMs)}).`
      : 'No live data saved yet. Connect to the internet once to download it.',
  }
}
