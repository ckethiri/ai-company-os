import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import './App.css'
import { API_BASE, roleLabel } from './api'

const TERMINAL_STATUSES = new Set(['done', 'dropped', 'failed'])

function StepList({ steps, emptyText }) {
  if (!steps || steps.length === 0) {
    return emptyText ? <div className="step-empty">{emptyText}</div> : null
  }
  return (
    <ul className="step-list">
      {steps.map((s, i) => (
        <li key={i} className="step-item">
          <span className={`step-tool step-tool-${s.tool?.toLowerCase()}`}>{s.tool}</span>
          <span className="step-summary">{s.summary}</span>
        </li>
      ))}
    </ul>
  )
}

export default function TaskDetail() {
  const { projectId, taskId } = useParams()
  const [task, setTask] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let cancelled = false
    let timer = null

    const load = async () => {
      try {
        const res = await fetch(`${API_BASE}/company/projects/${projectId}/tasks/${taskId}`)
        if (!res.ok) throw new Error(`task not found (${res.status})`)
        const data = await res.json()
        if (cancelled) return
        setTask(data)
        if (!TERMINAL_STATUSES.has(data.status)) {
          timer = setTimeout(load, 1500)
        }
      } catch (e) {
        if (!cancelled) setError(e.message)
      }
    }
    load()

    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [projectId, taskId])

  if (error) {
    return (
      <div className="app">
        <div className="topbar">
          <Link to={`/projects/${projectId}`} className="back-link">← Back to project</Link>
        </div>
        <div className="panel task-detail-panel">
          <p className="empty-hint">Couldn't load this task: {error}</p>
        </div>
      </div>
    )
  }

  if (!task) {
    return (
      <div className="app">
        <div className="topbar">
          <Link to={`/projects/${projectId}`} className="back-link">← Back to project</Link>
        </div>
        <div className="panel task-detail-panel">
          <p className="empty-hint">Loading…</p>
        </div>
      </div>
    )
  }

  return (
    <div className="app">
      <div className="topbar">
        <Link to={`/projects/${projectId}`} className="back-link">← Back to project</Link>
        <span className={`task-status ${task.status}`}>{task.status}</span>
      </div>

      <div className="panel task-detail-panel">
        <h1 className="task-detail-title">{task.title}</h1>
        <div className="task-meta" style={{ marginBottom: 20 }}>
          <span>{roleLabel(task.owner)}</span>
          {task.instance_id && <span className="mono">{task.instance_id}</span>}
          {task.model && <span className={`model-badge ${task.model}`}>{task.model}</span>}
          <span>depends on: {task.depends_on?.length ? task.depends_on.join(', ') : 'nothing'}</span>
        </div>

        {task.output_ref && (
          <p style={{ fontSize: 13, color: 'var(--text-dim)', marginBottom: 20 }}>
            output: <span className="mono">{task.output_ref}</span>
          </p>
        )}

        {task.status === 'in_progress' && (
          <>
            <h2>Live Execution</h2>
            {task.live_steps?.length > 0 ? (
              <div className="attempt-card live-steps-card">
                <StepList steps={task.live_steps} />
              </div>
            ) : (
              <div className="empty-hint">Working… no tool calls observed yet.</div>
            )}
          </>
        )}

        <h2>Attempt History</h2>
        {(!task.history || task.history.length === 0) ? (
          <div className="empty-hint">No attempts recorded yet — this task hasn't started.</div>
        ) : (
          task.history.map((attempt, i) => (
            <div key={i} className="attempt-card">
              <div className="attempt-header">
                <span className="attempt-number">Attempt {attempt.attempt}</span>
                <span className={`task-status ${attempt.qa_pass ? 'done' : 'rejected'}`}>
                  {attempt.qa_pass ? 'QA PASS' : 'QA REJECT'}
                </span>
              </div>
              <div className="attempt-row">
                <span className="attempt-label">Built by</span>
                <span className="mono">{attempt.instance_id}</span>
                <span className={`model-badge ${attempt.model}`}>{attempt.model}</span>
              </div>
              {attempt.dev_steps?.length > 0 && (
                <div className="attempt-row attempt-row-steps">
                  <span className="attempt-label">Steps taken</span>
                  <StepList steps={attempt.dev_steps} />
                </div>
              )}
              <div className="attempt-row">
                <span className="attempt-label">Summary</span>
                <span>{attempt.dev_summary || '(no summary)'}</span>
              </div>
              {attempt.files_written?.length > 0 && (
                <div className="attempt-row">
                  <span className="attempt-label">Files</span>
                  <span className="mono">{attempt.files_written.join(', ')}</span>
                </div>
              )}
              {attempt.qa_steps?.length > 0 && (
                <div className="attempt-row attempt-row-steps">
                  <span className="attempt-label">QA steps</span>
                  <StepList steps={attempt.qa_steps} />
                </div>
              )}
              <div className="attempt-row">
                <span className="attempt-label">
                  {attempt.qa_instance_id ? `QA (${attempt.qa_instance_id})` : 'QA'}
                </span>
                <span>{attempt.qa_reason}</span>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
