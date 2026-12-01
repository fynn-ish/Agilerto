import { useEffect, useState } from 'react'
import { Download, Phone, X } from 'lucide-react'
import { fetchHotlines } from '../api'
import Modal from './Modal'

const NATIONAL = { agency: 'National Emergency Hotline', number: '911', verified: true }

export default function HotlinesDialog({ open, health, onClose }) {
  const [numbers, setNumbers] = useState([NATIONAL])

  useEffect(() => {
    let active = true
    fetchHotlines().then((results) => {
      if (!active || !results?.length) return
      const callable = results.filter((entry) => /\d/.test(entry.number))
      const national = callable.find((entry) => entry.number === '911') ?? NATIONAL
      setNumbers([national, ...callable.filter((entry) => entry.number !== '911')])
    })
    return () => { active = false }
  }, [health])

  if (!open) return null

  return (
    <Modal className="hotline-dialog" labelledBy="hotline-title" onClose={onClose}>
      <button type="button" className="close-button" onClick={onClose} aria-label="Close emergency hotlines" autoFocus>
        <X size={18} />
      </button>
      <div className="dialog-heading">
        <div className="danger-icon"><Phone size={20} /></div>
        <div>
          <p className="eyebrow">Immediate assistance</p>
          <h2 id="hotline-title">Emergency Hotlines</h2>
        </div>
      </div>
      <p className="dialog-copy">For life-threatening emergencies, call the national emergency hotline first.</p>
      <div className="offline-badge-row">
        <span className="offline-badge"><Download size={12} /> Available offline once saved</span>
      </div>
      <div className="contact-list">
        {numbers.map(({ number, agency, verified }) => (
          <div className="contact-row" key={`${agency}-${number}`}>
            <div className="contact-info">
              <strong>{agency}</strong>
              <span className="contact-number mono">{number}</span>
              {number !== '911' && !verified && <small className="text-muted">Unverified</small>}
            </div>
            <a href={`tel:${number.replace(/[^\d+]/g, '')}`} aria-label={`Call ${agency} at ${number}`} className="call-button">
              <Phone size={16} /> <span>Call</span>
            </a>
          </div>
        ))}
      </div>
    </Modal>
  )
}
