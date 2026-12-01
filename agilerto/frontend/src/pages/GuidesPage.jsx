import { useEffect, useState } from 'react'
import { BookOpen, Check, ChevronRight, Download, Info, X } from 'lucide-react'
import { fetchSafetyGuides } from '../api'
import Modal from '../components/Modal'
import { checklistItems, guideContent, guides } from './guideContent'

const CHECKLIST_KEY = 'agilerto-checklist'
const PHASES = ['before', 'during', 'after']

function loadChecklist() {
  try {
    const saved = JSON.parse(localStorage.getItem(CHECKLIST_KEY))
    if (Array.isArray(saved)) return new Set(checklistItems.filter((item) => saved.includes(item.id)).map((item) => item.id))
  } catch { /* The checklist also works without storage. */ }
  return new Set()
}

export default function GuidesPage() {
  const [open, setOpen] = useState(null)
  const [checked, setChecked] = useState(loadChecklist)
  const [reference, setReference] = useState([])
  const close = () => setOpen(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchSafetyGuides(controller.signal).then((records) => {
      if (!controller.signal.aborted) setReference(records)
    }).catch((error) => {
      if (error.name !== 'AbortError') setReference([])
    })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    try { localStorage.setItem(CHECKLIST_KEY, JSON.stringify([...checked])) } catch { /* Storage is optional. */ }
  }, [checked])

  function toggle(id) {
    setChecked((previous) => {
      const next = new Set(previous)
      if (next.delete(id)) return next
      return next.add(id)
    })
  }

  return (
    <main className="page-shell">
      <div className="page-heading">
        <div className="heading-icon"><BookOpen /></div>
        <div>
          <h1>Safety Guides</h1>
          <p>Learn what to do before, during, and after different disasters.</p>
        </div>
      </div>

      <div className="guide-grid">
        {guides.map((guide) => (
          <button type="button" className="guide-card" key={guide.title} onClick={() => setOpen(guide)}>
            <span className="guide-icon"><guide.icon size={27} /></span>
            <span><strong>{guide.title}</strong><small>{guide.description}</small></span>
            <ChevronRight aria-hidden="true" />
          </button>
        ))}
      </div>

      <button type="button" className="checklist-card" onClick={() => setOpen('checklist')}>
        <span className="checklist-icon"><Check size={27} /></span>
        <span>
          <strong>Emergency Preparedness Checklist</strong>
          <small>Essential supplies and preparation steps for any disaster · {checked.size}/{checklistItems.length} checked</small>
        </span>
        <ChevronRight aria-hidden="true" />
      </button>
      <p className="offline-note"><Info size={17} /><span><strong>Offline-ready information</strong> Safety guides are included with Agilerto.</span></p>

      {open === 'checklist' && <ChecklistDrawer checked={checked} onToggle={toggle} onClose={close} />}
      {open && open !== 'checklist' && <GuideDrawer guide={open} reference={reference} onClose={close} />}
    </main>
  )
}

function DrawerHeading({ title, subtitle, icon: Icon, checklist = false, onClose }) {
  return (
    <header className="drawer-header">
      <div className="drawer-title-row">
        <span className={checklist ? 'checklist-icon' : 'guide-icon'}><Icon size={24} /></span>
        <div>
          <h2 id="drawer-title">{title}</h2>
          <p className="drawer-subtitle">{subtitle}</p>
        </div>
      </div>
      <div className="drawer-badges"><span className="offline-badge"><Download size={12} /> Offline saved</span></div>
      <button type="button" autoFocus className="close-button" onClick={onClose} aria-label={checklist ? 'Close checklist' : 'Close guide'}>
        <X size={18} />
      </button>
    </header>
  )
}

function GuideDrawer({ guide, reference, onClose }) {
  const [phase, setPhase] = useState('before')
  const content = guideContent[guide.title]
  const records = reference.filter((record) => record.hazard === guide.hazard && record.phase === phase)

  return (
    <Modal className="guide-drawer" labelledBy="drawer-title" onClose={onClose}>
      <DrawerHeading title={guide.title} subtitle="Safety Guide" icon={guide.icon} onClose={onClose} />
      <div className="guide-tabs" role="group" aria-label="Preparedness stage">
        {PHASES.map((item) => (
          <button type="button" key={item} className={`guide-tab${phase === item ? ' active' : ''}`}
            aria-pressed={phase === item} onClick={() => setPhase(item)}>{item}</button>
        ))}
      </div>
      <div className="guide-steps">
        <ol>
          {content[phase].map((step, index) => (
            <li className="guide-step" key={step}>
              <span className="step-number mono" aria-hidden="true">{index + 1}</span><p>{step}</p>
            </li>
          ))}
        </ol>
        {records.length > 0 && (
          <details className="update-details">
            <summary>Saved reference guidance</summary>
            {records.map((record) => (
              <article key={record.title} className="guide-reference">
                <h3>{record.title}</h3>
                <p>{record.body}</p>
                <small>{record.source}{!record.verified && ' · Unverified'}</small>
              </article>
            ))}
          </details>
        )}
      </div>
      <div className="guide-source"><span className="citation-pill mono">Source: {content.source}</span></div>
    </Modal>
  )
}

function ChecklistDrawer({ checked, onToggle, onClose }) {
  const total = checklistItems.length
  const progress = Math.round(checked.size / total * 100)

  return (
    <Modal className="guide-drawer checklist-drawer" labelledBy="drawer-title" onClose={onClose}>
      <DrawerHeading title="Emergency Preparedness Checklist" subtitle="Essential supplies and preparation steps"
        icon={Check} checklist onClose={onClose} />
      <div className="checklist-progress">
        <div className="progress-bar" role="progressbar" aria-label="Checklist progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress}>
          <div className="progress-fill" style={{ width: `${progress}%` }} />
        </div>
        <span className="progress-text mono">{checked.size}/{total} items ({progress}%)</span>
      </div>
      <div className="checklist-items">
        {checklistItems.map(({ id, label }) => (
          <label key={id} className={`checklist-item${checked.has(id) ? ' checked' : ''}`}>
            <input type="checkbox" checked={checked.has(id)} onChange={() => onToggle(id)} />
            <span className="checkbox-visual" aria-hidden="true">{checked.has(id) && <Check size={14} />}</span>
            <span className={`item-label${checked.has(id) ? ' checked-label' : ''}`}>{label}</span>
          </label>
        ))}
      </div>
      <div className="guide-source"><span className="citation-pill mono">Source: NDRRMC / Philippine Red Cross</span></div>
    </Modal>
  )
}
