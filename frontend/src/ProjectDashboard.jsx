import { useEffect, useMemo, useReducer, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import './App.css'
import { API_BASE, ROLES, OPTIONAL_ROLES, roleLabel } from './api'
import TaskGraph from './TaskGraph'

const initialState = {
  projectId: null,
  brief: null,
  runStatus: 'idle', // idle | running | awaiting_client | awaiting_approval | done | failed | interrupted
  discoveryQuestions: [],
  proposal: null, // { architectureNote, taskCount }
  simulateClient: false,
  teamShape: null,
  tasks: {}, // id -> {id, title, owner, status, attempt, model, instance_id}
  activeInstances: {}, // instance_id -> {role, model, taskId}
  feed: [],
  costByModel: { opus: 0, sonnet: 0, haiku: 0 },
  totalCost: 0,
  finalSummary: null,
  artifactFiles: [],
}

function feedPush(state, { kind, from, to, text, taskId }) {
  return [{ id: state.feed.length, kind, from, to, text, taskId, ts: Date.now() }, ...state.feed].slice(0, 80)
}

function reducer(state, action) {
  switch (action.type) {
    case 'reset':
      return { ...initialState, projectId: action.projectId, runStatus: 'running' }

    case 'resumed':
      return { ...state, runStatus: 'running' }

    case 'discovery_answered':
      return { ...state, runStatus: 'running' }

    case 'proposal_decided':
      return { ...state, runStatus: 'running', proposal: null }

    case 'hydrate': {
      // Populates state from GET /company/projects/:id when landing on an
      // already-running or already-done project (via the project list or
      // a page reload) — SSE only streams events from subscribe-time
      // onward, so without this the task list/status would stay empty
      // until the next live event happened to arrive.
      const snap = action.snapshot
      const tasks = {}
      for (const t of snap.tasks || []) tasks[t.id] = t
      const statusMap = { done: 'done', failed: 'failed', interrupted: 'interrupted', awaiting_client: 'awaiting_client', awaiting_approval: 'awaiting_approval' }
      return {
        ...state,
        projectId: action.projectId,
        brief: snap.brief,
        runStatus: statusMap[snap.status] || 'running',
        discoveryQuestions: snap.discovery_questions || [],
        simulateClient: !!snap.simulate_client,
        teamShape: snap.team_shape && Object.keys(snap.team_shape).length ? snap.team_shape : null,
        tasks,
        totalCost: action.totalCost || 0,
      }
    }

    case 'hydrate_chat': {
      // Persisted chat history (see Ledger.record_chat backend-side) —
      // fixes the feed going empty on navigation away/back or a reload.
      // Stored oldest-first on disk; feed is rendered newest-first.
      const messages = action.messages || []
      const feed = messages.map((m, i) => ({
        id: i, kind: m.kind, from: m.from, to: m.to, text: m.text, taskId: m.taskId, ts: Date.now(),
      })).reverse()
      return { ...state, feed }
    }

    case 'sse': {
      const event = action.event
      switch (event.type) {
        case 'agent_started': {
          const instanceId = event.payload?.instance_id || event.agent
          const activeInstances = {
            ...state.activeInstances,
            [instanceId]: { role: event.agent, taskId: event.task_id, model: event.model },
          }
          let tasks = state.tasks
          if (event.task_id && tasks[event.task_id]) {
            tasks = { ...tasks, [event.task_id]: { ...tasks[event.task_id], model: event.model } }
          }
          return { ...state, activeInstances, tasks }
        }
        case 'agent_finished': {
          const instanceId = event.payload?.instance_id || event.agent
          const activeInstances = { ...state.activeInstances }
          delete activeInstances[instanceId]
          const cost = event.payload?.cost_usd || 0
          const model = event.model
          const costByModel = { ...state.costByModel, [model]: (state.costByModel[model] || 0) + cost }
          const statusLine = event.payload?.status_line
          const feed = statusLine
            ? feedPush(state, {
                kind: 'message', from: event.payload?.from_display || roleLabel(event.agent),
                to: event.payload?.to_display, text: statusLine, taskId: event.task_id,
              })
            : state.feed
          return { ...state, activeInstances, costByModel, totalCost: state.totalCost + cost, feed }
        }
        case 'decision': {
          const p = event.payload
          const text = typeof p === 'string' ? p : p?.text
          const from = typeof p === 'object' ? p?.from_display : roleLabel(event.agent)
          const to = typeof p === 'object' ? p?.to_display : undefined
          return { ...state, feed: feedPush(state, { kind: 'decision', from, to, text, taskId: event.task_id }) }
        }
        case 'hire': {
          return {
            ...state,
            feed: feedPush(state, {
              kind: 'hire', from: event.payload?.from_display || 'HR', to: event.payload?.to_display, text: event.payload?.line,
            }),
          }
        }
        case 'task_status': {
          const prev = state.tasks[event.task_id] || { id: event.task_id }
          const tasks = { ...state.tasks, [event.task_id]: { ...prev, ...event.payload, id: event.task_id } }
          return { ...state, tasks }
        }
        case 'qa_verdict': {
          const p = event.payload || {}
          const verdictText = p.pass ? `✓ Approved — ${p.reason}` : `✗ Changes requested — ${p.reason}`
          return {
            ...state,
            feed: feedPush(state, { kind: p.pass ? 'qa-pass' : 'qa-reject', from: p.from_display, to: p.to_display, text: verdictText, taskId: event.task_id }),
          }
        }
        case 'reassignment': {
          const tasks = state.tasks[event.task_id]
            ? { ...state.tasks, [event.task_id]: { ...state.tasks[event.task_id], reassigned: true } }
            : state.tasks
          return {
            ...state,
            tasks,
            feed: feedPush(state, {
              kind: 'reassignment', from: event.payload?.from_display, to: event.payload?.to_display,
              text: event.payload?.reason, taskId: event.task_id,
            }),
          }
        }
        case 'run_complete': {
          // No separate feed message here — the CEO's agent_finished
          // message for this same call already posted a conversational
          // version; this event just flips run status and populates the
          // artifact panel's summary text.
          return { ...state, runStatus: 'done', finalSummary: event.payload?.summary }
        }
        case 'team_shape': {
          return { ...state, teamShape: event.payload }
        }
        case 'discovery_questions': {
          const p = event.payload || {}
          const questions = p.questions || []
          const text = `Before the team gets started, a few quick questions: ${questions.map((q, i) => `(${i + 1}) ${q}`).join(' ')}`
          return {
            ...state,
            runStatus: 'awaiting_client',
            discoveryQuestions: questions,
            feed: feedPush(state, { kind: 'decision', from: p.from_display, to: p.to_display, text }),
          }
        }
        case 'change_request_started': {
          const p = event.payload || {}
          const text = `Change request: ${p.request}`
          return {
            ...state,
            runStatus: 'running',
            finalSummary: null,
            feed: feedPush(state, { kind: 'decision', from: p.from_display, to: p.to_display, text }),
          }
        }
        case 'proposal_ready': {
          const p = event.payload || {}
          const text = `Proposal ready — ${p.task_count} task(s) planned. ${p.architecture_note || ''}`
          return {
            ...state,
            runStatus: 'awaiting_approval',
            proposal: { architectureNote: p.architecture_note, taskCount: p.task_count },
            feed: feedPush(state, { kind: 'decision', from: p.from_display, to: p.to_display, text }),
          }
        }
        case 'run_failed': {
          return { ...state, runStatus: 'failed', feed: feedPush(state, { kind: 'reassignment', from: 'System', text: event.payload?.error }) }
        }
        default:
          return state
      }
    }

    case 'artifact_files':
      return { ...state, artifactFiles: action.files || [] }

    default:
      return state
  }
}

function CostBar({ label, model, value, max }) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 0
  return (
    <div className="cost-bar-item">
      <div className="row">
        <span>{label}</span>
        <span>${value.toFixed(3)}</span>
      </div>
      <div className="cost-bar-track">
        <div className={`cost-bar-fill ${model}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}

function ChatMessage({ item }) {
  return (
    <div className={`chat-item chat-${item.kind}`}>
      <div className="chat-header">
        <span className="chat-from">{item.from || 'System'}</span>
        {item.to && <span className="chat-arrow">→</span>}
        {item.to && <span className="chat-to">{item.to}</span>}
        {item.taskId && <span className="chat-task-chip">{item.taskId}</span>}
      </div>
      <div className="chat-bubble">{item.text}</div>
    </div>
  )
}

export default function ProjectDashboard() {
  const { projectId } = useParams()
  const [state, dispatch] = useReducer(reducer, initialState)
  const [answers, setAnswers] = useState([])
  const [submittingAnswers, setSubmittingAnswers] = useState(false)
  const [revisionText, setRevisionText] = useState('')
  const [showRevisionBox, setShowRevisionBox] = useState(false)
  const [submittingProposal, setSubmittingProposal] = useState(false)
  const [changeRequestText, setChangeRequestText] = useState('')
  const [submittingChangeRequest, setSubmittingChangeRequest] = useState(false)
  const [changeRequestSent, setChangeRequestSent] = useState(false)
  const esRef = useRef(null)

  // Hydrate from the current snapshot first — this page is now reached by
  // navigating to a URL (fresh submission, project list, or a reload), not
  // only by just having submitted a brief in-place, so on mount there may
  // already be tasks/status/cost to show before any live event arrives.
  useEffect(() => {
    if (!projectId) return
    fetch(`${API_BASE}/company/projects/${projectId}`)
      .then((r) => r.json())
      .then((d) => dispatch({ type: 'hydrate', projectId, snapshot: d.snapshot, totalCost: d.total_cost_usd }))
  }, [projectId])

  // Persisted chat history — fixes the feed going empty when navigating
  // away from the project and back, or reloading the page.
  useEffect(() => {
    if (!projectId) return
    fetch(`${API_BASE}/company/projects/${projectId}/chat`)
      .then((r) => r.json())
      .then((d) => dispatch({ type: 'hydrate_chat', messages: d.messages }))
  }, [projectId])

  useEffect(() => {
    if (!projectId) return
    if (esRef.current) esRef.current.close()

    const es = new EventSource(`${API_BASE}/company/projects/${projectId}/events`)
    esRef.current = es
    const eventTypes = ['agent_started', 'agent_finished', 'decision', 'task_status', 'qa_verdict', 'reassignment', 'run_complete', 'team_shape', 'run_failed', 'hire', 'discovery_questions', 'proposal_ready', 'change_request_started']
    eventTypes.forEach((type) => {
      es.addEventListener(type, (e) => {
        dispatch({ type: 'sse', event: JSON.parse(e.data) })
      })
    })

    return () => es.close()
  }, [projectId])

  useEffect(() => {
    if (state.runStatus !== 'done') setChangeRequestSent(false)
  }, [state.runStatus])

  useEffect(() => {
    if (state.runStatus !== 'done' || !state.projectId) return
    fetch(`${API_BASE}/company/projects/${state.projectId}/artifact-files`)
      .then((r) => r.json())
      .then((d) => dispatch({ type: 'artifact_files', files: d.files }))
  }, [state.runStatus, state.projectId])

  const resumeProject = async () => {
    if (!projectId) return
    const res = await fetch(`${API_BASE}/company/projects/${projectId}/resume`, { method: 'POST' })
    if (res.ok) dispatch({ type: 'resumed' })
  }

  const submitDiscoveryAnswers = async (skip) => {
    if (!projectId || submittingAnswers) return
    setSubmittingAnswers(true)
    try {
      const res = await fetch(`${API_BASE}/company/projects/${projectId}/answers`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ answers, skip }),
      })
      if (res.ok) {
        dispatch({ type: 'discovery_answered' })
        setAnswers([])
      }
    } finally {
      setSubmittingAnswers(false)
    }
  }

  const submitProposalDecision = async (action) => {
    if (!projectId || submittingProposal) return
    if (action === 'revise' && !revisionText.trim()) {
      setShowRevisionBox(true)
      return
    }
    setSubmittingProposal(true)
    try {
      const res = await fetch(`${API_BASE}/company/projects/${projectId}/proposal`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action, feedback: revisionText }),
      })
      if (res.ok) {
        dispatch({ type: 'proposal_decided' })
        setRevisionText('')
        setShowRevisionBox(false)
      }
    } finally {
      setSubmittingProposal(false)
    }
  }

  const submitChangeRequest = async () => {
    if (!projectId || !changeRequestText.trim() || submittingChangeRequest) return
    setSubmittingChangeRequest(true)
    try {
      const res = await fetch(`${API_BASE}/company/projects/${projectId}/change-request`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ request: changeRequestText }),
      })
      if (res.ok) {
        setChangeRequestText('')
        setChangeRequestSent(true)
      }
    } finally {
      setSubmittingChangeRequest(false)
    }
  }

  const maxCost = Math.max(...Object.values(state.costByModel), 0.001)
  const taskList = useMemo(() => Object.values(state.tasks), [state.tasks])
  const htmlPreview = state.artifactFiles.find((f) => f.endsWith('.html'))

  const instancesByRole = useMemo(() => {
    const grouped = {}
    for (const [instanceId, info] of Object.entries(state.activeInstances)) {
      grouped[info.role] = grouped[info.role] || []
      grouped[info.role].push({ instanceId, ...info })
    }
    return grouped
  }, [state.activeInstances])

  return (
    <div className="app">
      <div className="topbar">
        <Link to="/" className="back-link">← Company</Link>
        <span className="project-brief-heading">{state.brief || 'Loading project…'}</span>
        {state.projectId && <span className={`status-pill ${state.runStatus}`}>{state.runStatus}</span>}
        {state.simulateClient && <span className="autopilot-badge" title="An AI is playing the client on this project">Auto-pilot</span>}
        {state.runStatus === 'interrupted' && (
          <button className="resume-button" onClick={resumeProject}>Resume project</button>
        )}
      </div>

      {state.runStatus === 'awaiting_client' && state.discoveryQuestions.length > 0 && (
        <div className="discovery-panel">
          <h2>The Account Manager has a few questions before the team starts</h2>
          {state.discoveryQuestions.map((q, i) => (
            <div key={i} className="discovery-field">
              <label>{q}</label>
              <input
                value={answers[i] || ''}
                onChange={(e) => setAnswers((a) => {
                  const next = [...a]
                  next[i] = e.target.value
                  return next
                })}
                placeholder="Your answer…"
              />
            </div>
          ))}
          <div className="discovery-actions">
            <button className="discovery-submit" disabled={submittingAnswers} onClick={() => submitDiscoveryAnswers(false)}>
              {submittingAnswers ? 'Submitting…' : 'Submit answers'}
            </button>
            <button className="discovery-skip" disabled={submittingAnswers} onClick={() => submitDiscoveryAnswers(true)}>
              Skip — build without these
            </button>
          </div>
        </div>
      )}

      {state.runStatus === 'awaiting_approval' && state.proposal && (
        <div className="discovery-panel">
          <h2>Proposal ready — {state.proposal.taskCount} task(s) planned</h2>
          {state.proposal.architectureNote && <p className="proposal-note">{state.proposal.architectureNote}</p>}
          <p className="proposal-hint">Review the proposed task list in the graph below, then approve to start building or request one revision.</p>
          {showRevisionBox && (
            <div className="discovery-field">
              <label>What should change?</label>
              <input
                value={revisionText}
                onChange={(e) => setRevisionText(e.target.value)}
                placeholder="e.g. also add a pricing section"
                autoFocus
              />
            </div>
          )}
          <div className="discovery-actions">
            <button className="discovery-submit" disabled={submittingProposal} onClick={() => submitProposalDecision('approve')}>
              {submittingProposal ? 'Submitting…' : 'Approve — start building'}
            </button>
            <button className="discovery-skip" disabled={submittingProposal} onClick={() => submitProposalDecision('revise')}>
              {showRevisionBox ? 'Submit revision' : 'Request a revision'}
            </button>
          </div>
        </div>
      )}

      <div className="grid">
        <div className="panel">
          <h2>Org Chart</h2>
          {ROLES.map((role) => {
            const activeList = instancesByRole[role.key] || []
            const isOptionalAndOff = OPTIONAL_ROLES.has(role.key) && state.teamShape && state.teamShape[role.key] === false
            if (isOptionalAndOff && activeList.length === 0) return null
            if (activeList.length === 0) {
              return (
                <div key={role.key} className="org-node">
                  <span className="dot" />
                  <div className="info">
                    <div className="role-name">{role.label}</div>
                  </div>
                  <span className={`model-badge ${role.model}`}>{role.model}</span>
                </div>
              )
            }
            return activeList.map((inst) => {
              const task = inst.taskId ? state.tasks[inst.taskId] : null
              return (
                <div key={inst.instanceId} className="org-node active">
                  <span className="dot" />
                  <div className="info">
                    <div className="role-name">{role.label} <span className="mono">{inst.instanceId}</span></div>
                    <div className="role-task">{task?.title || 'working…'}</div>
                  </div>
                  <span className={`model-badge ${inst.model}`}>{inst.model}</span>
                </div>
              )
            })
          })}
        </div>

        <div className="panel">
          <h2>Task DAG</h2>
          {taskList.length === 0 ? (
            <div className="empty-hint">Submit a brief to watch the company decompose and build it.</div>
          ) : (
            <TaskGraph tasks={taskList} projectId={state.projectId} />
          )}
        </div>

        <div className="panel">
          <h2>Team Chat</h2>
          {state.feed.length === 0 ? (
            <div className="empty-hint">Real exchanges between the CEO, Architect, Delivery Manager, and engineers appear here live.</div>
          ) : (
            state.feed.map((item) => <ChatMessage key={item.id} item={item} />)
          )}
        </div>

        <div className="cost-strip">
          <div className="cost-total">
            ${state.totalCost.toFixed(4)}
            <span className="label">API-equivalent cost</span>
          </div>
          <div className="cost-bars">
            <CostBar label="Opus" model="opus" value={state.costByModel.opus} max={maxCost} />
            <CostBar label="Sonnet" model="sonnet" value={state.costByModel.sonnet} max={maxCost} />
            <CostBar label="Haiku" model="haiku" value={state.costByModel.haiku} max={maxCost} />
          </div>
        </div>
      </div>

      {state.runStatus === 'done' && (
        <div className="panel" style={{ margin: '0 14px 14px' }}>
          <h2>Delivered Artifact</h2>
          {htmlPreview ? (
            <a
              className="open-preview-button"
              href={`${API_BASE}/company-artifacts/${state.projectId}/artifact/${htmlPreview}`}
              target="_blank"
              rel="noreferrer"
            >
              Open live preview in a new tab ↗
            </a>
          ) : (
            state.artifactFiles.map((f) => (
              <a key={f} className="artifact-file-link" href={`${API_BASE}/company-artifacts/${state.projectId}/artifact/${f}`} target="_blank" rel="noreferrer">
                {f}
              </a>
            ))
          )}
          {state.finalSummary && <p style={{ fontSize: 13, marginTop: 10 }}>{state.finalSummary}</p>}
        </div>
      )}

      {state.runStatus === 'done' && (
        <div className="panel change-request-panel" style={{ margin: '0 14px 14px' }}>
          <h2>Request a change</h2>
          {changeRequestSent ? (
            <p className="proposal-hint">Submitted — the team is on it. This page will update live as the change is built.</p>
          ) : (
            <>
              <p className="proposal-hint">Something to add or fix on this delivered project? The Delivery Manager will scope it against the existing build.</p>
              <div className="discovery-field">
                <input
                  value={changeRequestText}
                  onChange={(e) => setChangeRequestText(e.target.value)}
                  placeholder="e.g. also add a pricing section"
                />
              </div>
              <div className="discovery-actions">
                <button className="discovery-submit" disabled={submittingChangeRequest || !changeRequestText.trim()} onClick={submitChangeRequest}>
                  {submittingChangeRequest ? 'Submitting…' : 'Submit change request'}
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}
