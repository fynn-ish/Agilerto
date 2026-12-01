import { Zap } from 'lucide-react'
import ExternalLink from './ExternalLink'
import { clock, round, timeAgo } from '../time'

const SHOWN = 5

export default function QuakeCard({ quakes, nowMs, online }) {
  const { has_data: hasData, count, items, radius_km: radius, days, min_magnitude: minMagnitude } = quakes
  const latest = items[0]
  return (
    <article className="update-card earthquake-card">
      <div className="update-card-header">
        <h2 className="update-label mono">LATEST EARTHQUAKE</h2>
        <span className={`severity-pill ${!online || quakes.stale ? 'offline' : 'normal'}`}>
          {!hasData ? 'UNAVAILABLE' : quakes.stale ? 'STALE DATA' : online ? 'USGS RECORDS' : 'SAVED DATA'}
        </span>
      </div>
      {latest ? (
        <div className="quake-body">
          <div className="quake-icon"><Zap size={32} /></div>
          <div>
            <strong className="mono">M{round(latest.magnitude, 1)}</strong>
            <h3>{latest.place || 'Location unknown'}</h3>
            <span className="update-description">{clock(latest.occurred_at)} · {latest.distance_km} km away</span>
          </div>
        </div>
      ) : <p className="update-description">{hasData ? 'No earthquakes of this size were recorded nearby.' : 'No earthquake data has been downloaded yet.'}</p>}
      <p className="update-description">Magnitude {minMagnitude}+ within {radius} km in the last {days} days.</p>
      {items.length > 0 && (
        <details className="update-details">
          <summary>Recorded earthquakes ({count})</summary>
          <ul className="divide-y divide-line">
            {items.slice(0, SHOWN).map((quake) => (
              <li key={quake.ext_id} className="py-2">
                <strong>M{round(quake.magnitude, 1)} · {quake.place || 'Location unknown'}</strong>
                <br />{quake.distance_km} km away
                {quake.depth_km != null && ` · Depth ${round(quake.depth_km)} km`}
                {' · '}{timeAgo(quake.occurred_at, nowMs)}
                {quake.url && <> · <ExternalLink href={quake.url}>USGS page</ExternalLink></>}
              </li>
            ))}
          </ul>
          {count > SHOWN && <p>Showing the {SHOWN} most recent of {count}.</p>}
        </details>
      )}
      {quakes.stale && hasData && <p className="facility-notice">The saved earthquake feed is old.</p>}
      <p className="update-meta mono">USGS{quakes.fetched_at && ` · Updated ${clock(quakes.fetched_at)}`}. Check PHIVOLCS for official Philippine reports.</p>
    </article>
  )
}
