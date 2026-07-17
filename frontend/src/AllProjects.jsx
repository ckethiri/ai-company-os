import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import './App.css'
import { API_BASE } from './api'

const POLL_MS = 4000

function statusClass(status) {
  if (status === 'done') return 'done'
  if (status === 'failed') return 'failed'
  if (status === 'interrupted') return 'interrupted'
  if (status === 'awaiting_client') return 'awaiting_client'
  if (status === 'awaiting_approval') return 'awaiting_approval'
  return 'running'
}

export default function AllProjects() {
  const [projects, setProjects] = useState(null)
  const [deletingId, setDeletingId] = useState(null)

  const loadProjects = async () => {
    try {
      const res = await fetch(`${API_BASE}/company/projects`)
      const d = await res.json()
      setProjects(d.projects || [])
    } catch {
      // transient — next poll retries
    }
  }

  useEffect(() => {
    loadProjects()
    const id = setInterval(loadProjects, POLL_MS)
    return () => clearInterval(id)
  }, [])

  const deleteProject = async (e, projectId) => {
    e.preventDefault()
    e.stopPropagation()
    if (!window.confirm('Delete this project permanently? This cannot be undone.')) return
    setDeletingId(projectId)
    try {
      const res = await fetch(`${API_BASE}/company/projects/${projectId}`, { method: 'DELETE' })
      if (res.ok) {
        setProjects((prev) => prev.filter((p) => p.project_id !== projectId))
      } else {
        const body = await res.json().catch(() => ({}))
        window.alert(body.detail || 'Could not delete this project.')
      }
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div className="app">
      <div className="topbar">
        <Link to="/" className="back-link">← Company</Link>
        <span className="project-brief-heading">All Projects — every brief this company has ever built, kept permanently</span>
      </div>

      <div className="panel all-projects-panel">
        {!projects ? (
          <div className="empty-hint">Loading…</div>
        ) : projects.length === 0 ? (
          <div className="empty-hint">No projects yet.</div>
        ) : (
          [...projects].reverse().map((p) => (
            <Link key={p.project_id} to={`/projects/${p.project_id}`} className="project-card-link">
              <div className="project-card">
                <div className="project-brief">{p.brief}</div>
                <div className="task-meta">
                  <span className={`status-pill ${statusClass(p.status)}`}>{p.status}</span>
                  <span className="mono">${p.total_cost_usd.toFixed(4)}</span>
                  <span className="mono project-id-chip">{p.project_id.slice(0, 8)}</span>
                  <button
                    className="delete-project-button"
                    disabled={deletingId === p.project_id}
                    onClick={(e) => deleteProject(e, p.project_id)}
                    title="Delete this project"
                  >
                    {deletingId === p.project_id ? 'Deleting…' : 'Delete'}
                  </button>
                </div>
              </div>
            </Link>
          ))
        )}
      </div>
    </div>
  )
}
