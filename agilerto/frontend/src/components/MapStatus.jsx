import { CheckCircle2, Download, Info } from 'lucide-react'

export default function MapStatus({ tiles, center }) {
  if (!tiles) return <p className="pt-1 text-xs text-muted">Checking the map…</p>
  const { mode, info } = tiles

  if (mode === 'local') {
    const [w, s, e, n] = info.bounds
    const inside = center.lng >= w && center.lng <= e && center.lat >= s && center.lat <= n
    return (
      <>
        <p className="pmtiles-indicator" role="status" title={info.name || info.file}>
          <Download size={14} /> Offline map ready (PMTiles) <CheckCircle2 size={14} />
        </p>
        {!inside && <p className="map-status-toast" role="status"><Info size={14} /> This location is outside the offline map area. Markers still work.</p>}
      </>
    )
  }
  return (
    <p className="map-status-toast" role="status">
      <Info size={14} /> <span><strong>Online map.</strong> The basemap needs internet. {info?.reason}</span>
    </p>
  )
}
