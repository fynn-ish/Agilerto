import { Bell, ChevronRight, CloudSun, WifiOff, Zap } from 'lucide-react'
import ChatPanel from '../components/ChatPanel'
import { clock, round } from '../time'

export default function HomePage({ hidden, dash, connection, location, navigate, onCite, onSelectFacility }) {
  return (
    <main className="page-shell home-page" hidden={hidden}>
      <div className="hero-grid">
        <div className="intro-column">
          <p className="civic-kicker mono">BATANGAS DRRM INFORMATION PORTAL</p>
          <h1>Need disaster<br />information?<br /><span>Ask Agilerto.</span></h1>
          <p className="lead">
            Disaster updates, nearby emergency facilities, and preparedness guides for {location.label}.
          </p>
          <SituationCard dash={dash} connection={connection} navigate={navigate} />
        </div>
        <ChatPanel location={location} onCite={onCite} onSelectFacility={onSelectFacility} navigate={navigate} />
      </div>
    </main>
  )
}

function SituationCard({ dash, connection, navigate }) {
  const { data, status } = dash
  const weather = data?.weather
  const quakes = data?.earthquakes
  const quake = quakes?.items[0]
  const advisories = data?.advisories
  const alerts = advisories?.items.filter((item) => item.category !== 'status') ?? []
  const loading = status === 'loading'
  const online = connection.label === 'Online'
  const label = loading ? 'CHECKING' : !data ? 'UNAVAILABLE' : online ? 'LATEST DATA' : 'SAVED DATA'

  return (
    <section className="situation-card" aria-labelledby="local-situation">
      <div className="card-title-row">
        <h2 id="local-situation">Local Situation</h2>
        <span className={`data-tag mono${online ? '' : ' offline'}`}>{label}</span>
      </div>
      <SituationItem icon={CloudSun} color="weather" label="Weather" onClick={() => navigate('updates', 'Weather')}
        value={weather ? `${round(weather.current.temp_c)}°C` : loading ? 'Loading…' : 'Unavailable'}
        detail={weather ? `${weather.current.condition} · ${round(weather.current.wind_kph)} km/h${weather.stale ? ' · Stale' : ''}` : 'Open-Meteo'} />
      <SituationItem icon={Zap} color="pulse" label="Latest Earthquake" onClick={() => navigate('updates', 'Earthquakes')}
        value={quake ? `M${round(quake.magnitude, 1)}` : loading ? 'Loading…' : quakes?.has_data ? 'None recorded' : 'Unavailable'}
        detail={quake ? `${quake.place || 'Location unknown'} · ${clock(quake.occurred_at)}${quakes.stale ? ' · Stale' : ''}` : 'USGS · Nearby earthquakes'} />
      <SituationItem icon={Bell} color="advisory" label="Official Advisories" onClick={() => navigate('updates', 'Advisories')}
        value={alerts.length ? `${alerts.length} saved ${alerts.length === 1 ? 'alert' : 'alerts'}` : loading ? 'Loading…' : advisories?.has_data ? 'No saved alerts' : 'Unavailable'}
        detail={advisories?.fetched_at ? `PAGASA / GDACS · ${clock(advisories.fetched_at)}${advisories.stale ? ' · Stale' : ''}` : 'PAGASA / GDACS'} />
      {!online && !loading && <p className="situation-status"><WifiOff size={13} />{connection.detail}</p>}
    </section>
  )
}

function SituationItem({ icon: Icon, color, label, value, detail, onClick }) {
  return (
    <button type="button" className="situation-item" onClick={onClick}>
      <span className={`${color}-icon`}><Icon size={20} /></span>
      <span><small>{label}</small><strong className="mono">{value}</strong><em>{detail}</em></span>
      <ChevronRight size={18} aria-hidden="true" />
    </button>
  )
}
