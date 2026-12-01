import { useState } from 'react'
import { Radio, RefreshCw, WifiOff } from 'lucide-react'
import { triggerRefresh } from '../api'
import AdvisoryCard from '../components/AdvisoryCard'
import NewsCard from '../components/NewsCard'
import QuakeCard from '../components/QuakeCard'
import WeatherCard from '../components/WeatherCard'

const TABS = ['Overview', 'Weather', 'Earthquakes', 'Advisories', 'News']

export default function UpdatesPage({ dash, connection, location, tab, setTab }) {
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const { data, nowMs, reload } = dash
  const online = connection.label === 'Online'

  async function refresh() {
    setBusy(true)
    setNote('')
    try {
      const result = await triggerRefresh()
      const groups = ['weather', 'earthquakes', 'advisories', 'news']
      if (result.status === 'cooldown') setNote(`Try again in ${result.retry_in_seconds} seconds.`)
      else if (result.status === 'offline') setNote('Live feeds are offline. Showing saved data.')
      else if (result.status === 'busy') setNote('A refresh is already running.')
      else if (groups.some((group) => result[group]?.ok === false)) setNote('Some feeds could not be updated. See Source status for details.')
      else setNote('Updates refreshed.')
    } catch {
      setNote('Could not reach the server.')
    } finally {
      reload()
      setBusy(false)
    }
  }

  const show = (name) => name === tab || tab === 'Overview'

  return (
    <main className="page-shell">
      <div className="page-heading">
        <div className="heading-icon"><Radio /></div>
        <div>
          <h1>Disaster Updates</h1>
          <p>Weather conditions, earthquake records, official advisories, and disaster news for {location.label}.</p>
        </div>
        <button className="outline-button refresh-button" type="button" onClick={refresh} disabled={busy} aria-busy={busy}>
          <RefreshCw size={15} aria-hidden="true" /> {busy ? 'Refreshing…' : 'Refresh now'}
        </button>
      </div>
      {!online && (
        <p className="offline-banner" role="status"><WifiOff size={16} />{connection.detail}</p>
      )}
      {note && <p className="refresh-note" role="status">{note}</p>}

      <div className="tabs" role="group" aria-label="Update categories">
        {TABS.map((item) => (
          <button type="button" className={tab === item ? 'active' : ''} aria-pressed={tab === item}
            onClick={() => setTab(item)} key={item}>{item}</button>
        ))}
      </div>

      {data && (
        <div className={`updates-content${tab === 'Overview' ? '' : ' single-update'}`}>
          {show('Weather') && <WeatherCard weather={data.weather} source={data.sources?.weather} nowMs={nowMs} online={online} />}
          {show('Earthquakes') && <QuakeCard quakes={data.earthquakes} nowMs={nowMs} online={online} />}
          {show('Advisories') && (data.advisories
            ? <AdvisoryCard advisories={data.advisories} nowMs={nowMs} onView={tab === 'Overview' ? () => setTab('Advisories') : undefined} />
            : <p className="empty-panel">No advisory records are in this saved dashboard.</p>)}
          {tab === 'News' && (data.news
            ? <NewsCard news={data.news} nowMs={nowMs} />
            : <p className="empty-panel">No news records are in this saved dashboard.</p>)}
        </div>
      )}
    </main>
  )
}
