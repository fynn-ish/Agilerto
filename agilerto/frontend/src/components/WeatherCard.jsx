import { CloudSun, Droplets, Waves, Wind } from 'lucide-react'
import { clock, dayLabel, round } from '../time'
import SourceHealth from './SourceHealth'

export default function WeatherCard({ weather, source, nowMs, online }) {
  const current = weather?.current
  return (
    <article className="update-card weather-card">
      <div className="update-card-header">
        <h2 className="update-label mono">WEATHER</h2>
        <span className={`severity-pill ${!online || weather?.stale ? 'offline' : 'normal'}`}>
          {!weather ? 'UNAVAILABLE' : weather.stale ? 'STALE DATA' : online ? 'FORECAST' : 'SAVED DATA'}
        </span>
      </div>
      {current ? (
        <>
          <div className="weather-body">
            <div className="weather-main">
              <CloudSun size={46} aria-hidden="true" />
              <div>
                <strong className="mono">{round(current.temp_c)}°C</strong>
                <p>{current.condition}</p>
              </div>
            </div>
            <div className="weather-stats">
              <div><Wind size={18} /><span>Wind <strong className="mono">{round(current.wind_kph)} km/h</strong></span></div>
              <div><Waves size={18} /><span>Humidity <strong className="mono">{round(current.humidity_pct)}%</strong></span></div>
              <div><Droplets size={18} /><span>Rain now <strong className="mono">{round(current.rain_mm, 1)} mm</strong></span></div>
            </div>
          </div>
          <p className="update-description">
            {weather.area}{weather.distance_km >= 1 && ` · ${weather.distance_km} km away`} · Feels like {round(current.feels_like_c)}°C
          </p>
          {weather.daily?.length > 0 && (
            <details className="update-details">
              <summary>Daily forecast</summary>
              <ul className="divide-y divide-line">
                {weather.daily.map((day, index) => (
                  <li key={day.date} className="py-2">
                    <strong>{dayLabel(day.date, index)}</strong> · {day.condition}
                    <br />{round(day.temp_min_c)} to {round(day.temp_max_c)}°C · {round(day.rain_chance_pct)}% rain chance · {round(day.rain_sum_mm, 1)} mm
                  </li>
                ))}
              </ul>
            </details>
          )}
          {weather.stale && <p className="facility-notice">Forecast data is old. Conditions may have changed.</p>}
        </>
      ) : (
        <p className="update-description">
          {source?.has_data ? 'No forecast is saved near this location. Try a monitored city.' : 'No forecast has been downloaded yet.'}
        </p>
      )}
      {source?.last_error && (
        <SourceHealth sources={[{
          name: 'Open-Meteo', checked: true, failing: true, last_error: source.last_error, last_success_at: source.last_success_at,
        }]} nowMs={nowMs} />
      )}
      <p className="update-meta mono">Open-Meteo forecast model{weather?.fetched_at && ` · Updated ${clock(weather.fetched_at)}`}. Check PAGASA for official warnings.</p>
    </article>
  )
}
