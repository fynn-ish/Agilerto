import { MapPin, Navigation, Phone } from 'lucide-react'
import { TYPE_BY_KEY } from '../constants'

export default function FacilityList({ facilities, selected, onSelect }) {
  return (
    <>
      {facilities.length > 0 ? (
        <ul className="facility-results">
          {facilities.map((facility) => {
            const type = TYPE_BY_KEY[facility.type]
            const isSelected = selected?.id === facility.id
            return (
              <li key={facility.id}>
                <button type="button" className={`facility-row accent-${type.accent}${isSelected ? ' selected' : ''}`}
                  aria-pressed={isSelected} onClick={() => onSelect(facility.id)}>
                  <span className={`facility-icon ${type.accent}`}><MapPin size={17} /></span>
                  <span>
                    <strong>{facility.name}</strong>
                    <span className="facility-meta-row">
                      <span className={`category-badge ${type.accent}`}>{type.single}</span>
                      {facility.address && <span>{facility.address}</span>}
                    </span>
                  </span>
                  <b className="mono">{facility.distance_km} km</b>
                </button>
              </li>
            )
          })}
        </ul>
      ) : <p className="facility-caption">No facilities match. Try a larger radius, a different location, or fewer filters.</p>}
      {selected && <FacilityDetail facility={selected} />}
    </>
  )
}

function FacilityDetail({ facility }) {
  const { accent, single } = TYPE_BY_KEY[facility.type]
  const destination = encodeURIComponent(`${facility.lat},${facility.lng}`)
  return (
    <article className={`selected-detail accent-${accent}`}>
      <div className="selected-detail-top">
        <p className="eyebrow">Selected facility</p>
        <span className={`category-badge ${accent}`}>{single}</span>
      </div>
      <h3>{facility.name}</h3>
      {facility.address && <p className="detail-address">{facility.address}</p>}
      {facility.capacity != null && <p>Capacity: about {facility.capacity} people</p>}
      {!facility.verified && <p className="facility-notice">Unverified</p>}
      {facility.phone && (
        <p className="detail-phone mono">
          <Phone size={13} /><a href={`tel:${facility.phone.replace(/[^\d+]/g, '')}`}>{facility.phone}</a>
        </p>
      )}
      <a className="outline-button directions-link" target="_blank" rel="noopener noreferrer"
        href={`https://www.google.com/maps/dir/?api=1&destination=${destination}`}>
        <Navigation size={15} /> Directions (online)
      </a>
    </article>
  )
}
