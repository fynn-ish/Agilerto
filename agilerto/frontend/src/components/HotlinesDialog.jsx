import { useEffect, useState } from 'react'
import { Download, Phone, X } from 'lucide-react'
import { fetchHotlines } from '../api'
import { PLACES } from '../constants'
import Modal from './Modal'

const NATIONAL_AREAS = new Set(['national', 'philippines'])
const NATIONAL = { agency: 'National Emergency Hotline', number: '911', area: 'National', verified: false }
const areaKey = (entry) => (entry.area ?? '').trim().toLocaleLowerCase()

export default function HotlinesDialog({ open, health, location, onClose }) {
  const [numbers, setNumbers] = useState([NATIONAL])
  const [areaFilter, setAreaFilter] = useState({ location, selectedArea: location.label })
  const filterArea = areaFilter.location === location ? areaFilter.selectedArea : location.label

  useEffect(() => {
    let active = true
    fetchHotlines().then((results) => {
      if (!active) return
      const callable = (results ?? []).filter((entry) => /\d/.test(entry.number))
      const national = callable.find((entry) => entry.number === '911') ?? NATIONAL
      setNumbers([national, ...callable.filter((entry) => entry.number !== '911')])
    })
    return () => { active = false }
  }, [health])

  if (!open) return null

  const availableAreas = [...new Set([
    ...PLACES.map((place) => place.name),
    ...numbers.map((entry) => entry.area).filter((area) => area && !NATIONAL_AREAS.has(area.trim().toLocaleLowerCase())),
    location.label,
  ])].sort((a, b) => a.localeCompare(b))
  const nationalNumbers = numbers.filter((entry) => NATIONAL_AREAS.has(areaKey(entry)))
  const localNumbers = numbers.filter((entry) => areaKey(entry) === filterArea.trim().toLocaleLowerCase()
    && !NATIONAL_AREAS.has(areaKey(entry)))

  return (
    <Modal className="hotline-dialog" labelledBy="hotline-title" onClose={onClose}>
      <button type="button" className="close-button" onClick={onClose} aria-label="Close emergency hotlines" autoFocus>
        <X size={18} />
      </button>
      <div className="dialog-heading">
        <div className="danger-icon"><Phone size={20} /></div>
        <div>
          <p className="eyebrow">Immediate assistance</p>
          <h2 id="hotline-title">Emergency Hotlines</h2>
        </div>
      </div>
      <p className="dialog-copy">For life-threatening emergencies, call the national emergency hotline first.</p>
      <div className="offline-badge-row">
        <span className="offline-badge"><Download size={12} /> Available offline once saved</span>
      </div>
      <label className="hotline-location-filter" htmlFor="hotline-municipality">
        Filter by municipality
        <select id="hotline-municipality" value={filterArea}
          onChange={(event) => setAreaFilter({ location, selectedArea: event.target.value })}>
          {availableAreas.map((area) => <option key={area} value={area}>{area}</option>)}
        </select>
      </label>
      <div className="contact-list">
        <h3 className="contact-group-title">Main emergency numbers</h3>
        {nationalNumbers.map(({ number, agency, verified }) => (
          <div className="contact-row" key={`${agency}-${number}`}>
            <div className="contact-info">
              <strong>{agency}</strong>
              <span className="contact-number mono">{number}</span>
              {!verified && <small className="text-muted">Unverified</small>}
            </div>
            <a href={`tel:${number.replace(/[^\d+]/g, '')}`} aria-label={`Call ${agency} at ${number}`} className="call-button">
              <Phone size={16} /> <span>Call</span>
            </a>
          </div>
        ))}
        {localNumbers.length > 0 && (
          <>
            <h3 className="contact-group-title">For {filterArea}</h3>
            {localNumbers.map(({ number, agency, verified }) => (
              <div className="contact-row" key={`${agency}-${number}`}>
                <div className="contact-info">
                  <strong>{agency}</strong>
                  <span className="contact-number mono">{number}</span>
                  {!verified && <small className="text-muted">Unverified</small>}
                </div>
                <a href={`tel:${number.replace(/[^\d+]/g, '')}`} aria-label={`Call ${agency} at ${number}`} className="call-button">
                  <Phone size={16} /> <span>Call</span>
                </a>
              </div>
            ))}
          </>
        )}
        {localNumbers.length === 0 && (
          <p className="hotline-empty">
            {['map', 'gps'].includes(location.source) && filterArea === location.label
              ? 'Choose the municipality for this location above to show local hotlines.'
              : `No local hotline is listed for ${filterArea} yet.`}
          </p>
        )}
      </div>
    </Modal>
  )
}
