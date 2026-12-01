import { FACILITY_TYPES } from '../constants'

export default function TypeFilter({ active, onToggle, onReset }) {
  return (
    <div className="filter-row" role="group" aria-label="Facility types">
      <button type="button" className={`filter${active.size === FACILITY_TYPES.length ? ' active' : ''}`}
        aria-pressed={active.size === FACILITY_TYPES.length} onClick={onReset}>All</button>
      {FACILITY_TYPES.map((type) => (
        <button type="button" key={type.key} className={`filter${active.has(type.key) ? ' active' : ''}`}
          onClick={() => onToggle(type.key)} aria-pressed={active.has(type.key)}>
          <span className="filter-dot" style={{ backgroundColor: type.color }} aria-hidden="true" />{type.label}
        </button>
      ))}
    </div>
  )
}
