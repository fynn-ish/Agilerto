// Thin API client. Responses are mirrored to localStorage so the last result
// still shows if the connection to the backend drops mid-emergency.
const read = (key) => {
  try { return JSON.parse(localStorage.getItem(key)) } catch { return null }
}
const write = (key, value) => {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* storage full or blocked */ }
}

async function getJson(url, signal) {
  const res = await fetch(url, { signal })
  if (!res.ok) throw new Error(`Request failed (${res.status})`)
  return res.json()
}

export async function fetchFacilities({ lat, lng, radius }, signal) {
  const key = `cache:facilities:${lat.toFixed(2)},${lng.toFixed(2)},${radius}`
  try {
    const data = await getJson(`/api/facilities?lat=${lat}&lng=${lng}&radius_km=${radius}&limit=500`, signal)
    write(key, { data, savedAt: new Date().toISOString() })
    return { data, fromCache: false }
  } catch (err) {
    if (err.name === 'AbortError') throw err
    const cached = read(key)
    if (cached) return { data: cached.data, fromCache: true, savedAt: cached.savedAt }
    throw err
  }
}

export async function fetchHotlines() {
  try {
    const data = await getJson('/api/emergency-numbers')
    write('cache:hotlines', data)
    return data.numbers
  } catch {
    return read('cache:hotlines')?.numbers ?? null
  }
}

export async function fetchSafetyGuides(signal) {
  const key = 'cache:safety-guides'
  try {
    const data = await getJson('/api/safety-guides', signal)
    write(key, data)
    return data.guides
  } catch (err) {
    if (err.name === 'AbortError') throw err
    return read(key)?.guides ?? []
  }
}

export async function fetchHealth(signal) {
  const data = await getJson('/api/health', signal)
  return data.status === 'ok'
}

// Weather + earthquakes + sync status for a location. Mirrored to localStorage like facilities.
export async function fetchDashboard({ lat, lng }, signal) {
  const key = `cache:dashboard:${lat.toFixed(2)},${lng.toFixed(2)}`
  try {
    const data = await getJson(`/api/dashboard?lat=${lat}&lng=${lng}`, signal)
    write(key, { data, savedAt: new Date().toISOString() })
    return { data, fromCache: false }
  } catch (err) {
    if (err.name === 'AbortError') throw err
    const cached = read(key)
    if (cached) return { data: cached.data, fromCache: true, savedAt: cached.savedAt }
    throw err
  }
}

// "Refresh now" button: asks the backend to re-download weather and earthquakes.
export async function triggerRefresh() {
  const res = await fetch('/api/refresh', { method: 'POST' })
  if (!res.ok) throw new Error(`Refresh failed (${res.status})`)
  return res.json()
}

// Ask the assistant. Answers come only from saved records and always carry citations.
export async function askChat({ question, lat, lng }, signal) {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, lat, lng }),
    signal,
  })
  if (!res.ok) {
    const err = new Error(`The assistant returned an error (${res.status})`)
    err.status = res.status
    err.retryAfter = Number(res.headers.get('Retry-After')) || null    // set when too many questions were asked
    throw err
  }
  return res.json()
}

// Is the local AI (Ollama) running, and is the model installed?
export async function fetchAiStatus(signal) {
  try { return await getJson('/api/ai/status', signal) } catch { return null }
}

// Which map tiles can be used: a local offline file if the backend has a usable one, otherwise online tiles.
export async function fetchTilesInfo(signal) {
  try { return await getJson('/api/tiles/info', signal) } catch { return null }
}
