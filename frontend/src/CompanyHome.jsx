import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import './App.css'
import { API_BASE, ROLES, roleLabel } from './api'

const POLL_MS = 3000

const EMPTY_DETAILS = {
  target_audience: '', must_haves: '', out_of_scope: '', design_notes: '', deadline: '', budget_ceiling: '',
}

const DETAIL_FIELDS = [
  { key: 'target_audience', label: 'Target audience', placeholder: 'e.g. small coffee shop owners' },
  { key: 'must_haves', label: 'Must-haves', placeholder: 'e.g. contact form, at least 5 menu items' },
  { key: 'out_of_scope', label: 'Explicitly out of scope', placeholder: 'e.g. no payment processing' },
  { key: 'design_notes', label: 'Design / brand notes', placeholder: 'e.g. warm earthy palette, serif headings' },
  { key: 'deadline', label: 'Deadline', placeholder: 'e.g. by Friday' },
  { key: 'budget_ceiling', label: 'Budget ceiling', placeholder: 'e.g. $2 API-equivalent' },
]

export default function CompanyHome() {
  const navigate = useNavigate()
  const [brief, setBrief] = useState('')
  const [showDetails, setShowDetails] = useState(false)
  const [details, setDetails] = useState(EMPTY_DETAILS)
  const [simulateClient, setSimulateClient] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [roster, setRoster] = useState(null)
  const [projects, setProjects] = useState([])
  const [activity, setActivity] = useState([])
  const esRef = useRef(null)

  useEffect(() => {
    let cancelled = false
    const poll = async () => {
      try {
        const [rosterRes, projectsRes] = await Promise.all([
          fetch(`${API_BASE}/company/roster`),
          fetch(`${API_BASE}/company/projects`),
        ])
        if (cancelled) return
        setRoster(await rosterRes.json())
        setProjects((await projectsRes.json()).projects || [])
      } catch {
        // transient — next poll will retry
      }
    }
    poll()
    const id = setInterval(poll, POLL_MS)
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [])

  // Company-wide activity: hires and contractor sign-offs, regardless of
  // which project triggered them — this is what makes the elastic
  // contractor model visible/legible without reading logs.
  useEffect(() => {
    if (esRef.current) esRef.current.close()
    const es = new EventSource(`${API_BASE}/company/events`)
    esRef.current = es
    ;['hire', 'release', 'promotion'].forEach((type) => {
      es.addEventListener(type, (e) => {
        const data = JSON.parse(e.data)
        setActivity((prev) => [{ id: prev.length, type, ...data.payload, ts: Date.now() }, ...prev].slice(0, 30))
      })
    })
    return () => es.close()
  }, [])

  const submitBrief = async (e) => {
    e.preventDefault()
    if (!brief.trim() || submitting) return
    setSubmitting(true)
    try {
      const res = await fetch(`${API_BASE}/company/projects`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ brief, ...details, simulate_client: simulateClient }),
      })
      const { project_id } = await res.json()
      setDetails(EMPTY_DETAILS)
      setShowDetails(false)
      setSimulateClient(false)
      navigate(`/projects/${project_id}`)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="app">
      <div className="topbar">
        <h1>AI Company OS</h1>
        <Link to="/projects" className="all-projects-link">All Projects →</Link>
      </div>

      <section className="intake-hero">
        <div className="intake-hero-inner">
          <label className="intake-hero-label" htmlFor="brief-input">Describe the project brief</label>
          <form className="brief-form" onSubmit={submitBrief}>
            <input id="brief-input" value={brief} onChange={(e) => setBrief(e.target.value)} />
            <button type="submit" disabled={submitting}>
              {submitting ? 'Submitting…' : 'Submit to the company'}
            </button>
          </form>
          <div className="intake-secondary">
            <button
              type="button"
              className={`details-toggle ${showDetails ? 'active' : ''}`}
              onClick={() => setShowDetails((s) => !s)}
            >
              {showDetails ? 'Hide details' : '+ Details'}
            </button>
            <label className="simulate-client-toggle" title="An AI plays the client — answers discovery questions, approves the proposal, and may request one follow-up after delivery, with no human clicking anything.">
              <input type="checkbox" checked={simulateClient} onChange={(e) => setSimulateClient(e.target.checked)} />
              Simulate client (auto-pilot)
            </label>
          </div>

          {showDetails && (
            <div className="intake-details-panel">
              {DETAIL_FIELDS.map((f) => (
                <div key={f.key} className="intake-field">
                  <label>{f.label}</label>
                  <input
                    value={details[f.key]}
                    onChange={(e) => setDetails((d) => ({ ...d, [f.key]: e.target.value }))}
                    placeholder={f.placeholder}
                  />
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      <div className="home-grid">
        <div className="panel">
          <h2>Company Roster</h2>
          {!roster ? (
            <div className="empty-hint">Loading…</div>
          ) : (
            ROLES.map((role) => {
              const instances = roster[role.key] || []
              if (instances.length === 0) {
                return (
                  <div key={role.key} className="org-node">
                    <span className="dot" />
                    <div className="info">
                      <div className="role-name">{role.label}</div>
                      <div className="role-task">not yet hired</div>
                    </div>
                    <span className={`model-badge ${role.model}`}>{role.model}</span>
                  </div>
                )
              }
              return instances.map((inst) => (
                <div key={inst.instance_id} className={`org-node ${inst.status === 'busy' ? 'active' : ''}`}>
                  <span className="dot" />
                  <div className="info">
                    <div className="role-name">
                      {role.label} <span className="mono">{inst.instance_id}</span>
                      {inst.employment_type === 'contractor' && <span className="contractor-badge">contractor</span>}
                    </div>
                    <div className="role-task">
                      {inst.status === 'busy'
                        ? <Link to={`/projects/${inst.project_id}`}>working on project {inst.project_id?.slice(0, 8)}…</Link>
                        : 'idle'}
                    </div>
                    {inst.tasks_completed > 0 && (
                      <div className="role-track-record">
                        {inst.tasks_completed} task{inst.tasks_completed === 1 ? '' : 's'} done ·{' '}
                        {inst.first_attempt_passes}/{inst.tasks_completed} first-pass
                      </div>
                    )}
                  </div>
                  <span className={`model-badge ${inst.model}`}>{inst.model}</span>
                </div>
              ))
            })
          )}
        </div>

        <div className="panel">
          <h2>Live Projects</h2>
          {(() => {
            const live = projects.filter((p) => !['done', 'failed', 'interrupted'].includes(p.status))
            if (live.length === 0) {
              return <div className="empty-hint">No projects currently running. Submit a brief above to start one.</div>
            }
            return [...live].reverse().map((p) => (
              <Link key={p.project_id} to={`/projects/${p.project_id}`} className="project-card-link">
                <div className="project-card">
                  <div className="project-brief">{p.brief}</div>
                  <div className="task-meta">
                    <span className="status-pill running">{p.status}</span>
                    <span className="mono">${p.total_cost_usd.toFixed(4)}</span>
                  </div>
                </div>
              </Link>
            ))
          })()}
        </div>

        <div className="panel">
          <h2>Company Activity</h2>
          {activity.length === 0 ? (
            <div className="empty-hint">Hires and contractor sign-offs appear here live.</div>
          ) : (
            activity.map((a) => (
              <div key={a.id} className={`chat-item chat-${a.type === 'release' ? 'reassignment' : 'hire'}`}>
                {a.type === 'promotion' && <div className="chat-tag">🎉 promoted to full-time</div>}
                <div className="chat-header">
                  <span className="chat-from">{a.from_display}</span>
                  <span className="chat-arrow">→</span>
                  <span className="chat-to">{a.to_display}</span>
                </div>
                <div className="chat-bubble">{a.line}</div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
