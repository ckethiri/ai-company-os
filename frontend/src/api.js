export const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

export const ROLES = [
  { key: 'ceo', label: 'CEO', model: 'opus' },
  { key: 'architect', label: 'Principal Architect', model: 'opus' },
  { key: 'delivery_manager', label: 'Delivery Manager', model: 'sonnet' },
  { key: 'frontend_dev', label: 'Frontend Developer', model: 'sonnet' },
  { key: 'backend_dev', label: 'Backend Developer', model: 'sonnet' },
  { key: 'qa', label: 'QA / Reviewer', model: 'sonnet' },
  { key: 'ui_ux_designer', label: 'UI/UX Designer', model: 'sonnet' },
  { key: 'hr', label: 'HR', model: 'haiku' },
  { key: 'chief_of_staff', label: 'Chief of Staff', model: 'haiku' },
]

// Roles the CEO can turn on/off per project. Structural roles (ceo,
// architect, delivery_manager, hr, chief_of_staff) always exist regardless
// of team_shape and are never hidden.
export const OPTIONAL_ROLES = new Set(['frontend_dev', 'backend_dev', 'qa', 'ui_ux_designer'])

export function roleLabel(key) {
  return ROLES.find((r) => r.key === key)?.label || key
}
