import type { StateEnum } from '../types/api'

interface Props {
  label: string
  value: string
  state: StateEnum
  icon: string
}

// Map state to CSS class (drives colour via index.css)
const stateClass: Record<StateEnum, string> = {
  NORMAL:   'NORMAL',
  WARNING:  'WARNING',
  CRITICAL: 'CRITICAL',
}

export function StatusCard({ label, value, state, icon }: Props) {
  return (
    <div className="status-mini glass-card">
      <span className="status-mini-icon">{icon}</span>
      <span className="status-mini-label">{label}</span>
      <span className={`status-mini-value ${stateClass[state]}`}>{value}</span>
    </div>
  )
}
