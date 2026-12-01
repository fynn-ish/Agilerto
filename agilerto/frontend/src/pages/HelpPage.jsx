import { useEffect, useMemo, useState } from 'react'
import { ArrowRight, MapPin, Search } from 'lucide-react'
import { fetchTilesInfo } from '../api'
import { FACILITY_TYPES } from '../constants'
import FacilityMap from '../components/FacilityMap'
import FacilityList from '../components/FacilityList'
import LocationControls from '../components/LocationControls'
import MapStatus from '../components/MapStatus'
import TypeFilter from '../components/TypeFilter'
import { clock } from '../time'

const ALL_TYPES = FACILITY_TYPES.map((type) => type.key)

export default function HelpPage({ location, radius, onLocate, onRadius, selectedId, onSelect, cited, health, results }) {
  const [tiles, setTiles] = useState(null)
  const [active, setActive] = useState(() => new Set(ALL_TYPES))
  const [query, setQuery] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    fetchTilesInfo(controller.signal).then((info) => {
      if (controller.signal.aborted) return
      setTiles(info?.usable ? { mode: 'local', info } : { mode: 'online', info })
    })
    return () => controller.abort()
  }, [health])

  const search = query.trim().toLowerCase()
  const visible = useMemo(() => results.facilities.filter((facility) =>
    active.has(facility.type) && (!search || [facility.name, facility.address]
      .some((value) => value?.toLowerCase().includes(search)))),
  [results.facilities, active, search])

  const citedIds = useMemo(() => new Set(cited.map((facility) => facility.id)), [cited])
  const mapFacilities = useMemo(() => {
    const visibleIds = new Set(visible.map((facility) => facility.id))
    return [...visible, ...cited.filter((facility) => !visibleIds.has(facility.id))]
  }, [visible, cited])

  const selected = mapFacilities.find((facility) => facility.id === selectedId)
  const hasUnverified = visible.some((facility) => !facility.verified)

  function resetFilters() {
    setActive(new Set(ALL_TYPES))
    setQuery('')
  }

  function toggleType(type) {
    setActive((previous) => {
      const next = new Set(previous)
      if (next.delete(type)) return next
      return next.add(type)
    })
  }

  return (
    <main className="page-shell">
      <div className="page-heading">
        <div className="heading-icon"><MapPin /></div>
        <div>
          <h1>Find Help</h1>
          <p>Locate hospitals, evacuation centers, fire stations, and police stations near {location.label}.</p>
        </div>
      </div>

      <div className="help-layout">
        <section className="help-map-panel" aria-label="Search for nearby help">
          <LocationControls location={location} radius={radius} onLocate={onLocate} onRadius={onRadius} />
          <label className="search-box">
            <Search size={18} aria-hidden="true" />
            <input type="search" placeholder="Search for a facility, city, municipality, or barangay…"
              aria-label="Search facilities" value={query} onChange={(event) => setQuery(event.target.value)} />
          </label>
          <div id="map-panel" className="map-card">
            <FacilityMap center={location} radiusKm={radius} facilities={mapFacilities}
              selectedId={selected?.id} citedIds={citedIds} tiles={tiles} onSelect={onSelect}
              onPick={({ lat, lng }) => onLocate({ lat, lng, label: 'Pinned location', source: 'map' })} />
          </div>
          <TypeFilter active={active} onToggle={toggleType} onReset={() => setActive(new Set(ALL_TYPES))} />
          <MapStatus tiles={tiles} center={location} />
        </section>

        <section className="nearby-card" aria-label="Facility list" aria-busy={results.status === 'loading'}>
          <div className="card-title-row">
            <h2>Nearby Facilities{results.status === 'ready' && ` (${visible.length})`}</h2>
            <button type="button" onClick={resetFilters}>View All <ArrowRight size={14} /></button>
          </div>
          <p className="facility-caption">Within {radius} km · Nearest first</p>
          {results.status === 'loading' && <p role="status">Loading facilities…</p>}
          {results.status === 'error' && <p role="alert">Facilities could not be loaded. This area and radius have no saved results.</p>}
          {results.fromCache && <p className="facility-notice" role="status">Showing results saved on this device {clock(results.savedAt)}.</p>}
          {results.facilities.length === 500 && <p className="facility-notice">Showing the 500 nearest results returned by the server.</p>}
          {hasUnverified && <p className="facility-notice">Some places are unverified. Call ahead or confirm with your local DRRMO before travelling.</p>}
          {results.status === 'ready' && <FacilityList facilities={visible} selected={selected} onSelect={onSelect} />}
        </section>
      </div>
    </main>
  )
}
