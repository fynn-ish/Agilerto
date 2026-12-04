// Facility types: color + letter + shape together identify each type.
export const FACILITY_TYPES = [
  { key: 'hospital', label: 'Hospitals', single: 'Hospital', accent: 'hospital', letter: 'H', color: '#b91c1c' },
  { key: 'evacuation_center', label: 'Evacuation centers', single: 'Evacuation center', accent: 'evacuation', letter: 'E', color: '#15803d' },
  { key: 'fire_station', label: 'Fire stations', single: 'Fire station', accent: 'fire', letter: 'F', color: '#b45309' },
  { key: 'police_station', label: 'Police stations', single: 'Police station', accent: 'police', letter: 'P', color: '#1d4ed8' },
]
export const TYPE_BY_KEY = Object.fromEntries(FACILITY_TYPES.map((t) => [t.key, t]))

// Fallback when geolocation is blocked or unavailable. Approximate city-center coordinates.
export const PLACES = [
  { name: 'Lipa City', lat: 13.9411, lng: 121.1631 },
  { name: 'Tanauan City', lat: 14.0859, lng: 121.1497 },
  { name: 'Santo Tomas', lat: 14.1078, lng: 121.1414 },
  { name: 'Batangas City', lat: 13.7565, lng: 121.0583 },
  { name: 'Balayan', lat: 13.9381793, lng: 120.7294945 },
  { name: 'Bauan', lat: 13.7899158, lng: 121.0077783 },
  { name: 'Lemery', lat: 13.8834388, lng: 120.9138215 },
  { name: 'Nasugbu', lat: 14.0732603, lng: 120.6326531 },
  { name: 'Rosario', lat: 13.8454343, lng: 121.2063502 },
  { name: 'San Pascual', lat: 13.7878815, lng: 121.0210565 },
  { name: 'Tagaytay City', lat: 14.1153, lng: 120.9621 },
  { name: 'Calamba City', lat: 14.2117, lng: 121.1653 },
  { name: 'Santa Rosa City', lat: 14.3122, lng: 121.1114 },
  { name: 'San Pablo City', lat: 14.0683, lng: 121.3253 },
  { name: 'Lucena City', lat: 13.9373, lng: 121.6171 },
  { name: 'Imus City', lat: 14.4297, lng: 120.9367 },
]
export const DEFAULT_LOCATION = { lat: 13.9411, lng: 121.1631, label: 'Lipa City', source: 'default' }
export const RADIUS_OPTIONS = [3, 5, 10, 20, 25, 50]

// Online basemap fallback when local PMTiles are unavailable.
export const TILE_URL = import.meta.env.VITE_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
export const TILE_ATTRIBUTION = '&copy; OpenStreetMap contributors'
