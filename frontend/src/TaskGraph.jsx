import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { roleLabel } from './api'

// Layout constants (px). Nodes are fixed-size so SVG connector endpoints
// can be computed without measuring the DOM.
const NODE_W = 196
const NODE_H = 86
const GAP_X = 56
const GAP_Y = 18
const PAD = 8

// Topological layering from depends_on: no deps -> level 0, otherwise
// 1 + max(level of deps). Unknown deps are ignored; a cycle guard keeps
// malformed data from recursing forever (cycle members land at level 0).
function computeLevels(tasks) {
  const byId = {}
  for (const t of tasks) byId[t.id] = t
  const levels = {}
  const inStack = new Set()
  function levelOf(id) {
    if (levels[id] !== undefined) return levels[id]
    if (inStack.has(id)) return 0
    inStack.add(id)
    const deps = (byId[id]?.depends_on || []).filter((d) => byId[d])
    const lvl = deps.length === 0 ? 0 : 1 + Math.max(...deps.map(levelOf))
    inStack.delete(id)
    levels[id] = lvl
    return lvl
  }
  for (const t of tasks) levelOf(t.id)
  return levels
}

function GraphNode({ task, projectId, x, y }) {
  const status = task.status || 'pending'
  return (
    <Link
      to={`/projects/${projectId}/tasks/${task.id}`}
      className="task-card task-card-link task-graph-node"
      style={{ left: x, top: y, width: NODE_W, height: NODE_H }}
      title={task.title || `Task ${task.id}`}
    >
      <div className="task-title task-graph-title">
        <span className="mono">{task.id}</span> {task.title || `Task ${task.id}`}
      </div>
      <div className="task-meta task-graph-meta">
        <span className={`task-status ${status}`}>{status}</span>
        {task.model && <span className={`model-badge ${task.model}`}>{task.model}</span>}
        {task.reassigned && <span className="task-graph-flag">⟳</span>}
      </div>
      <div className="task-meta task-graph-meta">
        {task.owner && <span className="task-graph-owner">{roleLabel(task.owner)}</span>}
        {task.instance_id && <span className="mono">{task.instance_id}</span>}
      </div>
      <div className="task-card-hint">details →</div>
    </Link>
  )
}

export default function TaskGraph({ tasks, projectId }) {
  const layout = useMemo(() => {
    const levels = computeLevels(tasks)
    // Group tasks into columns by level, keeping insertion order within one.
    const columns = []
    for (const t of tasks) {
      const lvl = levels[t.id]
      columns[lvl] = columns[lvl] || []
      columns[lvl].push(t)
    }
    const maxRows = Math.max(0, ...columns.map((c) => (c ? c.length : 0)))
    const height = PAD * 2 + maxRows * NODE_H + Math.max(0, maxRows - 1) * GAP_Y
    const width = PAD * 2 + columns.length * NODE_W + Math.max(0, columns.length - 1) * GAP_X
    // Position: x by level; y by index within the column, with each column
    // vertically centered against the tallest one so chains read level.
    const pos = {}
    columns.forEach((col, lvl) => {
      if (!col) return
      const colH = col.length * NODE_H + (col.length - 1) * GAP_Y
      const offsetY = PAD + (height - PAD * 2 - colH) / 2
      col.forEach((t, i) => {
        pos[t.id] = {
          x: PAD + lvl * (NODE_W + GAP_X),
          y: offsetY + i * (NODE_H + GAP_Y),
        }
      })
    })
    // Edges: from each dependency's right edge to the dependent's left edge.
    const edges = []
    for (const t of tasks) {
      for (const dep of t.depends_on || []) {
        if (!pos[dep] || !pos[t.id]) continue
        edges.push({
          key: `${dep}->${t.id}`,
          x1: pos[dep].x + NODE_W,
          y1: pos[dep].y + NODE_H / 2,
          x2: pos[t.id].x,
          y2: pos[t.id].y + NODE_H / 2,
        })
      }
    }
    return { pos, edges, width, height }
  }, [tasks])

  if (tasks.length === 0) return null

  return (
    <div className="task-graph-scroll">
      <div className="task-graph-canvas" style={{ width: layout.width, height: layout.height }}>
        <svg
          className="task-graph-svg"
          width={layout.width}
          height={layout.height}
          viewBox={`0 0 ${layout.width} ${layout.height}`}
        >
          <defs>
            <marker id="task-graph-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0.5 L 7.5 4 L 0 7.5 Z" fill="var(--text-dim)" />
            </marker>
          </defs>
          {layout.edges.map((e) => {
            const midX = (e.x1 + e.x2) / 2
            return (
              <path
                key={e.key}
                d={`M ${e.x1} ${e.y1} C ${midX} ${e.y1}, ${midX} ${e.y2}, ${e.x2 - 3} ${e.y2}`}
                fill="none"
                stroke="var(--text-dim)"
                strokeOpacity="0.55"
                strokeWidth="1.5"
                markerEnd="url(#task-graph-arrow)"
              />
            )
          })}
        </svg>
        {tasks.map((t) => (
          <GraphNode key={t.id} task={t} projectId={projectId} x={layout.pos[t.id].x} y={layout.pos[t.id].y} />
        ))}
      </div>
    </div>
  )
}
