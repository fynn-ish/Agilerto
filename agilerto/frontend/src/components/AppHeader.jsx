import { BookOpen, ChevronDown, Home, MapPin, Phone, Radio, Wifi, WifiOff } from 'lucide-react'

const NAVIGATION = [
  { key: 'home', label: 'Home', icon: Home },
  { key: 'help', label: 'Find Help', icon: MapPin },
  { key: 'updates', label: 'Updates', icon: Radio },
  { key: 'guides', label: 'Safety Guides', icon: BookOpen },
]

function Navigation({ page, navigate, mobile = false }) {
  const buttonClass = mobile ? 'bottom-nav-item' : 'nav-link'
  return (
    <nav className={mobile ? 'bottom-nav mobile-only' : 'main-nav desktop-only'} aria-label="Primary navigation">
      {NAVIGATION.map(({ key, label, icon: Icon }) => (
        <button key={key} type="button" className={page === key ? buttonClass + ' active' : buttonClass}
          onClick={() => navigate(key)} aria-current={page === key ? 'page' : undefined}>
          <Icon size={mobile ? 20 : 15} aria-hidden="true" />
          <span>{label}</span>
        </button>
      ))}
    </nav>
  )
}

export default function AppHeader({ page, navigate, onHotlines, location, radius, connection }) {
  const connected = connection.label === 'Online'
  const checking = connection.label === 'Checking'
  const StatusIcon = connected || checking ? Wifi : WifiOff

  function openLocation() {
    navigate('help')
    requestAnimationFrame(() => document.getElementById('city-select')?.focus())
  }

  return (
    <>
      <header className="topbar">
        <button type="button" className="brand" onClick={() => navigate('home')} aria-label="Go to Agilerto home">
          <img src="/agilerto-logo.png" alt="" width={34} height={34} />
          <strong>AGILERTO</strong>
        </button>
        <Navigation page={page} navigate={navigate} />
        <div className="header-actions">
          <button type="button" className="location-pill" onClick={openLocation}
            aria-label={`Change location and search radius. ${location.label}, ${radius} km`}
            title={`${location.label} · ${radius} km`}>
            <MapPin size={14} aria-hidden="true" />
            <span className="location-label">{location.label}</span>
            <span className="location-radius mono">· {radius} km</span>
            <ChevronDown className="location-chevron" size={12} aria-hidden="true" />
          </button>
          <span className={`online-pill${connected ? '' : ' offline'}`} role="status" title={connection.detail}>
            <StatusIcon size={13} aria-hidden="true" />
            <span className={`status-dot ${connected ? 'online' : 'offline'}`} aria-hidden="true" />
            <span>{checking ? 'Checking' : connected ? 'Online' : 'Offline'}</span>
          </span>
          <button type="button" className="hotline-button" onClick={onHotlines} aria-label="Open emergency hotlines">
            <Phone size={15} aria-hidden="true" /> <span>Emergency Hotlines</span>
          </button>
        </div>
      </header>
      <Navigation page={page} navigate={navigate} mobile />
    </>
  )
}
