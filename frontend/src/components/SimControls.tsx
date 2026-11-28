import { useState } from 'react'

const SCENARIOS = [
  { id: 'normal',            label: 'Normal',             icon: '✅', activeClass: 'active-normal'   },
  { id: 'overheat',          label: 'Overheat',           icon: '🌡️', activeClass: 'active-overheat' },
  { id: 'gas_leak',          label: 'Gas Leak',           icon: '💨', activeClass: 'active-gas'      },
  { id: 'thermal_runaway',   label: 'Thermal Runaway',    icon: '🔥', activeClass: 'active-runaway'  },
  { id: 'sensor_disconnect', label: 'Sensor Disconnect',  icon: '📡', activeClass: 'active-sensor'   },
]

export function SimControls() {
  const [active, setActive]   = useState<string>('normal')
  const [status, setStatus]   = useState<string>('')

  const setScenario = async (scenario: string) => {
    try {
      const res = await fetch('/api/sim/scenario', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scenario }),
      })
      if (res.ok) {
        setActive(scenario)
        setStatus(`✓ Set to ${scenario}`)
        setTimeout(() => setStatus(''), 2000)
      } else {
        setStatus('Error setting scenario')
      }
    } catch {
      setStatus('Network error')
    }
  }

  return (
    <div className="glass-card sim-card">
      <div className="section-label">Simulation Mode</div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
        {SCENARIOS.map(s => (
          <button
            key={s.id}
            onClick={() => setScenario(s.id)}
            className={`sim-scenario-btn${active === s.id ? ` ${s.activeClass}` : ''}`}
          >
            <span style={{ fontSize: '1rem', lineHeight: 1 }}>{s.icon}</span>
            <span>{s.label}</span>
          </button>
        ))}
      </div>
      <div className="sim-status-text">{status}</div>
      <p className="sim-hint">
        Select a scenario to drive the simulator. Readings update within ~1 s.
      </p>
    </div>
  )
}
