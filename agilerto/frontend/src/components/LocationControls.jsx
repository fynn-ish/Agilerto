import { useEffect, useRef, useState } from 'react'
import { LocateFixed } from 'lucide-react'
import { PLACES, RADIUS_OPTIONS } from '../constants'

const GEO_ERRORS = {
  1: 'Location permission was denied. Choose your city or tap the map.',
  2: 'Your device could not determine its location. Choose your city or tap the map.',
  3: 'Finding your location timed out. Try again, choose your city, or tap the map.',
}

export default function LocationControls({ location, radius, onLocate, onRadius }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const gpsRequest = useRef(null)

  useEffect(() => {
    gpsRequest.current = null
    setBusy(false)
    return () => { gpsRequest.current = null }
  }, [location])

  function useMyLocation() {
    setError('')
    if (!navigator.geolocation || !window.isSecureContext) {
      // Browsers only allow GPS on https or localhost, not on a plain http LAN address.
      setError('GPS is not available on this connection. Choose your city or tap the map.')
      return
    }
    setBusy(true)
    const request = {}
    gpsRequest.current = request
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        if (gpsRequest.current !== request) return
        setBusy(false)
        onLocate({
          lat: pos.coords.latitude,
          lng: pos.coords.longitude,
          label: 'Your location',
          source: 'gps',
        })
      },
      (err) => {
        if (gpsRequest.current !== request) return
        setBusy(false)
        setError(GEO_ERRORS[err.code] || GEO_ERRORS[2])
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
    )
  }

  const selectedCity = ['default', 'manual'].includes(location.source) ? location.label : ''

  return (
    <section aria-label="Choose location" className="location-controls">
      <div className="location-fields">
        <button type="button" className="location-action" onClick={useMyLocation} disabled={busy}>
          <LocateFixed size={17} aria-hidden="true" />{busy ? 'Finding you…' : 'Use my location'}
        </button>

        <div className="location-field">
          <label htmlFor="city-select">City / Municipality</label>
          <select id="city-select" value={selectedCity} onChange={(event) => {
            const place = PLACES.find((entry) => entry.name === event.target.value)
            if (place) {
              setError('')
              onLocate({ lat: place.lat, lng: place.lng, label: place.name, source: 'manual' })
            }
          }}>
            <option value="" disabled>Select a city or municipality</option>
            {PLACES.map((place) => <option key={place.name}>{place.name}</option>)}
          </select>
        </div>

        <div className="location-field">
          <label htmlFor="radius-select">Search radius</label>
          <select id="radius-select" value={radius} onChange={(event) => onRadius(Number(event.target.value))}>
            {RADIUS_OPTIONS.map((option) => <option key={option} value={option}>{option} km</option>)}
          </select>
        </div>
      </div>
      <p className="facility-caption">Tap the map to search around a pin.</p>
      {error && <p className="facility-notice" role="alert">{error}</p>}
    </section>
  )
}
