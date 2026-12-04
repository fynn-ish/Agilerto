import { useCallback, useEffect, useState } from 'react'
import { Info } from 'lucide-react'
import { fetchHealth } from './api'
import { DEFAULT_LOCATION, RADIUS_OPTIONS } from './constants'
import AppHeader from './components/AppHeader'
import HotlinesDialog from './components/HotlinesDialog'
import { useDashboard } from './hooks/useDashboard'
import { useFacilities } from './hooks/useFacilities'
import { describeStatus } from './status'
import HomePage from './pages/HomePage'
import HelpPage from './pages/HelpPage'
import UpdatesPage from './pages/UpdatesPage'
import GuidesPage from './pages/GuidesPage'

function savedPreference(key, isValid, fallback) {
  try {
    const value = JSON.parse(localStorage.getItem(key))
    if (isValid(value)) return value
  } catch { /* Storage is optional. */ }
  return fallback
}

function savePreference(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* Storage is optional. */ }
}

export default function App() {
  const [page, setPage] = useState('home')
  const [updatesTab, setUpdatesTab] = useState('Overview')
  const [hotlinesOpen, setHotlinesOpen] = useState(false)
  const [location, setLocation] = useState(() => savedPreference('location',
    (value) => Number.isFinite(value?.lat) && Number.isFinite(value?.lng) && typeof value?.label === 'string',
    DEFAULT_LOCATION))
  const [radius, setRadius] = useState(() => savedPreference('radius', (value) => RADIUS_OPTIONS.includes(value), 10))
  const [health, setHealth] = useState(null)
  const [cited, setCited] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const dash = useDashboard(location)
  const facilities = useFacilities(location, radius, health)
  const connection = describeStatus(dash, health)

  useEffect(() => {
    let controller
    function checkHealth() {
      controller?.abort()
      const current = new AbortController()
      controller = current
      fetchHealth(current.signal)
        .then((ok) => { if (!current.signal.aborted) setHealth(ok) })
        .catch(() => { if (!current.signal.aborted) setHealth(false) })
    }
    checkHealth()
    const poll = setInterval(checkHealth, 30_000)
    window.addEventListener('online', checkHealth)
    window.addEventListener('offline', checkHealth)
    return () => {
      controller?.abort()
      clearInterval(poll)
      window.removeEventListener('online', checkHealth)
      window.removeEventListener('offline', checkHealth)
    }
  }, [])

  const navigate = useCallback((next, section = 'Overview') => {
    if (next === 'updates') setUpdatesTab(section)
    setPage(next)
    window.scrollTo(0, 0)
  }, [])

  const updateLocation = useCallback((next) => {
    setLocation(next)
    setSelectedId(null)
    setCited([])
    savePreference('location', next)
  }, [])

  function updateRadius(next) {
    setRadius(next)
    setSelectedId(null)
    savePreference('radius', next)
  }

  const showFacility = useCallback((facility) => {
    setCited((places) => places.some((place) => place.id === facility.id) ? places : [...places, facility])
    setSelectedId(facility.id)
    navigate('help')
  }, [navigate])

  return (
    <div className="app">
      <AppHeader page={page} navigate={navigate} location={location} radius={radius} connection={connection}
        onHotlines={() => setHotlinesOpen(true)} />

      {/* Keep the conversation when the user visits a source or switches views. */}
      <HomePage hidden={page !== 'home'} dash={dash} connection={connection} location={location}
        navigate={navigate} onCite={setCited} onSelectFacility={showFacility} />
      {page === 'help' && (
        <HelpPage location={location} radius={radius} onLocate={updateLocation} onRadius={updateRadius}
          selectedId={selectedId} onSelect={setSelectedId} cited={cited} health={health} results={facilities} />
      )}
      {page === 'updates' && (
        <UpdatesPage dash={dash} connection={connection} location={location} tab={updatesTab} setTab={setUpdatesTab} />
      )}
      {page === 'guides' && <GuidesPage />}

      <footer className="disclaimer">
        <Info size={15} aria-hidden="true" />
        Agilerto provides disaster information from available sources. For emergencies, contact official
        responders and follow local authority instructions.
      </footer>
      <HotlinesDialog open={hotlinesOpen} health={health} location={location} onClose={() => setHotlinesOpen(false)} />
    </div>
  )
}
