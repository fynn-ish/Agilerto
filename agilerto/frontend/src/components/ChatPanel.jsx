import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Send, ShieldAlert } from 'lucide-react'
import { askChat, fetchAiStatus } from '../api'
import headerMascot from '../assets/agilerto-chat-header.png'
import assistantEmblem from '../assets/agilerto-assistant-avatar.png'
import { clock } from '../time'
import ExternalLink from './ExternalLink'


const SUGGESTIONS = [
  "What's the latest weather update?",
  'Find nearby emergency facilities',
  'Are there recent earthquakes?',
  'What should I do during a typhoon?',
]
const TAGLISH_PROMPT = 'Paano maghanda para sa lindol?'

const KIND_LABEL = { facility: 'Place', hotline: 'Hotline', guide: 'Safety guide', weather: 'Weather', quake: 'Earthquake', advisory: 'Advisory', news: 'News' }
const CITE_SPLIT = /(\[\d+(?:\s*,\s*\d+)*\])/g
const CITE_ONE = /^\[(\d+(?:\s*,\s*\d+)*)\]$/

function AiBadge({ ai }) {
  const ready = ai?.running && ai.model_installed
  const label = ai === undefined ? 'Checking AI' : ready ? 'AI Ready' : ai ? 'Saved records' : 'AI unavailable'
  const detail = ready ? ai.model : ai?.message || 'The assistant service could not be reached.'
  return (
    <span className={`chat-status${ready ? '' : ' offline'}`} role="status" title={detail}>
      <span className={`status-dot ${ready ? 'online' : 'offline'}`} aria-hidden="true" />
      {label}
    </span>
  )
}

function Hotlines({ numbers, calm = false }) {
  if (!numbers?.length) return null
  return (
    <ul className="flex flex-wrap gap-2 pt-2">
      {numbers.map((n) => (
        <li key={`${n.agency}-${n.number}`}>
          <a
            href={`tel:${n.number.replace(/[^\d+]/g, '')}`}
            className={`inline-flex min-h-11 items-center gap-2 rounded-md border-2 px-3 font-bold ${calm ? 'border-brand text-brand hover:bg-brand hover:text-white' : 'border-alarm text-alarm hover:bg-alarm hover:text-white'}`}
          >
            <span className="text-lg tabular-nums">{n.number}</span>
            <span className="text-sm font-normal">{n.agency}</span>
          </a>
        </li>
      ))}
    </ul>
  )
}

// Replaces [1] and [1, 2] in the answer with buttons that jump to the matching source.
function AnswerText({ text, onCite }) {
  return (
    <p className="whitespace-pre-wrap leading-relaxed">
      {text.split(CITE_SPLIT).map((part, i) => {
        const m = part.match(CITE_ONE)
        if (!m) return <span key={i}>{part}</span>
        return m[1].split(',').map((x) => {
          const n = Number(x.trim())
          return (
            <button
              key={`${i}-${n}`}
              type="button"
              onClick={() => onCite(n)}
              aria-label={`Show source ${n}`}
              className="mx-0.5 rounded border border-line bg-paper px-1 text-sm font-bold text-brand hover:bg-brand hover:text-white"
            >
              [{n}]
            </button>
          )
        })
      })}
    </p>
  )
}

const OUTCOME_TITLE = {
  emergency: 'Emergency',
  distress: 'You are not alone',
  refused: 'Something I can’t answer',
  ai_unavailable: 'Showing saved records (the AI is not running)',
  fallback: 'Showing saved records (answer could not be verified)',
  no_sources: 'Nothing found in saved data',
  no_advisories: 'No saved advisory (this is not the same as no warning)',
  not_in_sources: 'Not in saved data',
  busy: 'Please wait',
}

function AssistantRow({ children }) {
  return (
    <div className="message assistant">
      <img src={assistantEmblem} alt="" width={36} height={36} />
      <div className="message-content">{children}</div>
    </div>
  )
}

function AssistantMessage({ msg, onSelectFacility }) {
  const r = msg.result
  const [active, setActive] = useState(null)
  const sources = useRef(null)
  const emergency = r.outcome === 'emergency'
  const distress = r.outcome === 'distress'

  function cite(n) {
    setActive(n)
    if (sources.current) sources.current.open = true
    const c = r.citations.find((x) => x.n === n)
    if (c?.facility) onSelectFacility(c.facility)
  }

  const guarded = emergency || distress || r.outcome === 'refused'

  return (
    <div data-assistant>
      <div className={guarded ? 'refusal-card' : 'assistant-bubble'}>
        {OUTCOME_TITLE[r.outcome] && (
          <div className={guarded ? 'refusal-header' : 'answer-heading'}>
            {guarded && <ShieldAlert size={18} />}
            <strong>{OUTCOME_TITLE[r.outcome]}</strong>
          </div>
        )}
        <AnswerText text={r.answer} onCite={cite} />
      </div>

      {(emergency || distress || ['refused', 'no_sources', 'not_in_sources', 'no_advisories'].includes(r.outcome)) && (
        <Hotlines numbers={r.emergency_numbers} calm={distress} />
      )}

      {r.ai_message && r.outcome === 'ai_unavailable' && <p className="pt-2 text-sm text-muted">{r.ai_message}</p>}

      {r.notices.map((n) => (
        <p key={n.text} role="status" className={`mt-2 rounded px-2 py-1 text-sm ${n.level === 'warn' ? 'bg-amber-100 text-amber-950' : 'bg-paper text-muted'}`}>
          {n.text}
        </p>
      ))}

      {r.citations.length > 0 && (
        <details ref={sources} className="chat-sources">
          <summary className="citation-pill mono">Sources ({r.citations.length})</summary>
          <ul className="space-y-1.5 pt-1">
            {r.citations.map((c) => (
              <li key={c.n}>
                <button
                  type="button"
                  onClick={() => cite(c.n)}
                  aria-pressed={active === c.n}
                  className={`block w-full rounded-md border bg-white p-2 text-left text-sm ${active === c.n ? 'border-ink border-2' : 'border-line'}`}
                >
                  <span className="font-bold">[{c.n}] {c.title}</span>
                  <span className="block text-muted">
                    {KIND_LABEL[c.kind]} · {c.source || 'Saved data'} ·{' '}
                    {c.as_of ? `as of ${clock(c.as_of)}` : 'saved reference data'}
                    {c.distance_km != null && <> · {c.distance_km} km from you</>}
                    {c.verified === false && <> · <span className="font-bold text-amber-900">Unverified</span></>}
                  </span>
                  {c.facility && <span className="font-bold text-brand underline underline-offset-2">Show on map</span>}
                </button>
                {c.url && <p className="px-2 pt-0.5 text-sm"><ExternalLink href={c.url}>Read at source</ExternalLink> <span className="text-muted">(needs internet)</span></p>}
              </li>
            ))}
          </ul>
        </details>
      )}

      <p className="pt-2 text-xs text-muted">
        {r.as_of ? `Data as of ${clock(r.as_of)}` : 'Based on saved reference data'}
        {' · '}{r.online ? 'Online' : 'Offline'}
        {r.model && <> · {r.model}</>}
        {' · '}{(r.elapsed_ms / 1000).toFixed(1)} s
      </p>
    </div>
  )
}

export default function ChatPanel({ location, onCite, onSelectFacility, navigate }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [ai, setAi] = useState(undefined)
  const abortRef = useRef(null)
  const scroller = useRef(null)

  useEffect(() => {
    let controller
    function checkAi() {
      controller?.abort()
      const current = new AbortController()
      controller = current
      fetchAiStatus(current.signal).then((status) => {
        if (!current.signal.aborted) setAi(status)
      })
    }
    checkAi()
    const poll = setInterval(checkAi, 30_000)
    window.addEventListener('online', checkAi)
    return () => {
      controller?.abort()
      abortRef.current?.abort()
      clearInterval(poll)
      window.removeEventListener('online', checkAi)
    }
  }, [])

  useEffect(() => {
    if (!loading) return undefined
    const tick = setInterval(() => setElapsed((value) => value + 1), 1000)
    return () => clearInterval(tick)
  }, [loading])

  useEffect(() => {
    const box = scroller.current
    if (!box) return
    if (messages.at(-1)?.role === 'assistant' && !loading) {
      const el = box.querySelectorAll('[data-assistant]')
      const last = el[el.length - 1]
      if (last) box.scrollTop += last.getBoundingClientRect().top - box.getBoundingClientRect().top - 4
    } else {
      box.scrollTop = box.scrollHeight
    }
  }, [messages, loading])

  async function send(text) {
    const question = text.trim()
    if (!question || abortRef.current) return
    const controller = new AbortController()
    abortRef.current = controller
    const timeout = setTimeout(() => controller.abort(), 200_000)
    setInput('')
    setMessages((previous) => [...previous, { role: 'user', text: question }])
    setElapsed(0)
    setLoading(true)
    try {
      const result = await askChat({ question, lat: location.lat, lng: location.lng }, controller.signal)
      setMessages((previous) => [...previous, { role: 'assistant', result }])
      onCite(result.citations.flatMap((citation) => citation.facility ? [citation.facility] : []))
    } catch (error) {
      const unreachable = error.status == null && !controller.signal.aborted
      const message = error.status === 429
        ? `Many questions were sent in a short time. Please wait about ${error.retryAfter ?? 60} seconds and try again. If this is an emergency, call 911.`
        : controller.signal.aborted ? 'The request was cancelled or timed out.'
          : 'Could not reach the assistant. For emergencies, call 911.'
      setMessages((previous) => [...previous, { role: 'assistant', error: message, unreachable }])
    } finally {
      clearTimeout(timeout)
      abortRef.current = null
      setLoading(false)
    }
  }

  return (
    <section className="chat-panel" aria-labelledby="assistant-heading">
      <header className="chat-heading">
        <img src={headerMascot} width={52} height={52} alt="" />
        <div>
          <p className="eyebrow">Your disaster information assistant</p>
          <h2 id="assistant-heading">Ask Agilerto</h2>
        </div>
        <AiBadge ai={ai} />
      </header>

      <div ref={scroller} className="messages" role="log" aria-label="Conversation" aria-live="polite">
        <AssistantRow>
          <div className="assistant-bubble">
            <p>Hello! I can help you with weather updates, earthquake information, nearby facilities, and safety guides for {location.label}. What do you need?</p>
          </div>
        </AssistantRow>
        {messages.map((message, index) => message.role === 'user' ? (
          <div className="message user" key={index}><div className="message-content"><p>{message.text}</p></div></div>
        ) : (
          <AssistantRow key={index}>
            {message.error ? (
              <div className="refusal-card" data-assistant role="alert">
                <p>{message.error}</p>
                {message.unreachable && (
                  <div className="chat-shortcuts">
                    <button type="button" className="citation-pill" onClick={() => navigate('guides')}>Open safety guides</button>
                    <button type="button" className="citation-pill" onClick={() => navigate('help')}>Find nearby help</button>
                  </div>
                )}
              </div>
            ) : <AssistantMessage msg={message} onSelectFacility={onSelectFacility} />}
          </AssistantRow>
        ))}
        {loading && (
          <AssistantRow>
            <div className="flex flex-wrap items-center gap-2" role="status">
              <div className="typing" aria-hidden="true"><span /><span /><span /></div>
              <span className="text-sm">Searching saved sources… {elapsed} s</span>
              <button type="button" className="citation-pill" onClick={() => abortRef.current?.abort()}>Cancel</button>
            </div>
            {elapsed > 20 && <p className="text-xs text-muted">The first answer can take a while while the model loads.</p>}
          </AssistantRow>
        )}
      </div>

      <div className="suggestions">
        {SUGGESTIONS.map((prompt) => (
          <button type="button" key={prompt} disabled={loading} onClick={() => send(prompt)}>
            {prompt} <ArrowRight size={16} aria-hidden="true" />
          </button>
        ))}
      </div>
      <div className="taglish-prompt">
        <button type="button" className="taglish-button" disabled={loading} onClick={() => send(TAGLISH_PROMPT)}>
          <span className="taglish-label">Try in Taglish:</span> “{TAGLISH_PROMPT}”
          <ArrowRight size={14} aria-hidden="true" />
        </button>
      </div>
      <form className="chat-form" onSubmit={(event) => { event.preventDefault(); send(input) }}>
        <input id="chat-input" value={input} maxLength={500} onChange={(event) => setInput(event.target.value)}
          placeholder="Ask a question..." aria-label="Ask Agilerto a question" />
        <button type="submit" aria-label="Send question" disabled={loading || !input.trim()}><Send size={20} /></button>
      </form>
    </section>
  )
}
