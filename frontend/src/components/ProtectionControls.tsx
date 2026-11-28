import { useState } from 'react'
import type { HardwareStatus, ControlLog, StateEnum } from '../types/api'

interface Props {
  hardware: HardwareStatus | null
  controlLogs: ControlLog[]
  systemState: StateEnum
  buzzerActive?: boolean
  onExecuteAction: (action: string, percent?: number) => Promise<{ success: boolean; message: string }>
}

export function ProtectionControls({
  hardware,
  controlLogs,
  systemState,
  buzzerActive = false,
  onExecuteAction,
}: Props) {
  const [feedback, setFeedback] = useState<{ message: string; isError: boolean } | null>(null)
  const [executing, setExecuting] = useState<string | null>(null)

  const handleAction = async (action: string, percent?: number) => {
    // Safety check for Close Relay
    if (action === 'close_relay' && systemState === 'CRITICAL') {
      const err = 'Cannot close relay while system is in CRITICAL state.'
      setFeedback({ message: err, isError: true })
      setTimeout(() => setFeedback(null), 5000)
      return
    }
    // Confirmation for dangerous actions
    if (action === 'emergency_shutdown') {
      if (!window.confirm('Are you sure? This cuts all power immediately.')) return
    } else if (action === 'open_relay') {
      if (!window.confirm('Disconnect battery pack from load?')) return
    }
    setExecuting(action)
    setFeedback(null)
    const res = await onExecuteAction(action, percent)
    setExecuting(null)
    setFeedback({ message: res.message, isError: !res.success })
    setTimeout(() => setFeedback(null), 5000)
  }

  // Hardware indicator flags
  const relayOpen   = hardware?.relay_open ?? false
  const coolingActive  = hardware?.cooling_enabled ?? false
  const chargingCut = hardware?.charging_cut ?? false
  const loadReduced = (hardware?.load_reduction_pct ?? 0) > 0
  const buzzerSounding = buzzerActive || (hardware?.buzzer_sounding ?? false)
  const mode = hardware?.mode ?? 'simulated'

  const indicators = [
    { label: 'Main Relay',      value: relayOpen   ? 'OPEN'          : 'CLOSED',      cls: relayOpen   ? 'alert' : 'ok' },
    { label: 'Active Cooling',  value: coolingActive ? 'ON (PUMP)' : 'OFF',           cls: coolingActive ? 'info' : 'ok' },
    { label: 'Charging',        value: chargingCut ? 'CUT'           : 'NORMAL',       cls: chargingCut ? 'warn' : 'ok' },
    { label: 'Inverter Load',   value: loadReduced ? `−${hardware?.load_reduction_pct}%` : 'FULL', cls: loadReduced ? 'warn' : 'ok' },
    { label: 'Audible Alarm',   value: buzzerSounding ? 'SOUNDING'   : 'SILENT',       cls: buzzerSounding ? 'warn' : 'ok' },
  ]

  return (
    <div className="glass-card protection-card">
      {/* Header */}
      <div className="flex-between">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: '1.1rem' }}>🛡️</span>
          <span style={{ fontFamily: 'var(--font-display)', fontSize: '0.7rem', letterSpacing: '0.14em', textTransform: 'uppercase', color: 'var(--text-2)' }}>
            Protection Controls
          </span>
        </div>
        <span className="mode-badge">Mode: {mode}</span>
      </div>

      {/* Hardware State Indicators */}
      <div className="hw-indicators">
        {indicators.map(({ label, value, cls }) => (
          <div key={label} className="hw-indicator">
            <span className="hw-indicator-label">{label}</span>
            <span className={`hw-indicator-val ${cls}`}>{value}</span>
          </div>
        ))}
      </div>

      {/* Feedback bar */}
      {feedback && (
        <div className={`feedback-bar ${feedback.isError ? 'error' : 'success'}`}>{feedback.message}</div>
      )}

      {/* Control buttons */}
      <div>
        <div className="section-label">Manual Actuator Overrides</div>
        <div className="ctrl-btn-grid">
          <button onClick={() => handleAction('open_relay')} disabled={executing !== null} className="ctrl-btn ctrl-btn-relay-open">
            {executing === 'open_relay' ? '…' : '🔌 Open Relay'}
          </button>
          <button onClick={() => handleAction('close_relay')} disabled={executing !== null} className="ctrl-btn ctrl-btn-relay-close">
            {executing === 'close_relay' ? '…' : '🔄 Close Relay'}
          </button>
          <button onClick={() => handleAction('cut_charging')} disabled={executing !== null} className="ctrl-btn ctrl-btn-charge-cut">
            {executing === 'cut_charging' ? '…' : '⚡ Cut Charging'}
          </button>
          <button onClick={() => handleAction('reduce_load', 50)} disabled={executing !== null} className="ctrl-btn ctrl-btn-load">
            {executing === 'reduce_load' ? '…' : '📉 Reduce Load'}
          </button>
          <button onClick={() => handleAction('enable_cooling')} disabled={executing !== null} className="ctrl-btn ctrl-btn-cooling">
            {executing === 'enable_cooling' ? '…' : '❄️ Cooling'}
          </button>
          <button onClick={() => handleAction('sound_buzzer')} disabled={executing !== null} className="ctrl-btn ctrl-btn-buzzer">
            {executing === 'sound_buzzer' ? '…' : '🔔 Sound Buzzer'}
          </button>
        </div>

        {/* Emergency Shutdown */}
        <div className="eshutdown-wrap" style={{ marginTop: 10 }}>
          <button
            onClick={() => handleAction('emergency_shutdown')}
            disabled={executing !== null}
            className="eshutdown-btn"
          >
            <span style={{ fontSize: '1.1rem' }}>🛑</span>
            {executing === 'emergency_shutdown' ? 'EXECUTING EMERGENCY SHUTDOWN…' : 'EMERGENCY SHUTDOWN (ALL SYSTEMS)'}
          </button>
        </div>
      </div>

      {/* Control Action Log */}
      <div>
        <div className="section-label">Recent Action Log</div>
        <div className="ctrl-log-scroll">
          {controlLogs.length === 0 ? (
            <p style={{ color: 'var(--text-3)', fontSize: '0.72rem', textAlign: 'center', padding: '12px' }}>No control actions recorded</p>
          ) : (
            <table className="ctrl-log-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Action</th>
                  <th>Source</th>
                  <th>Result</th>
                </tr>
              </thead>
              <tbody>
                {controlLogs.slice(0, 10).map((log) => (
                  <tr key={log.id}>
                    <td style={{ color: 'var(--text-3)', whiteSpace: 'nowrap' }}>{new Date(log.ts_utc).toLocaleTimeString()}</td>
                    <td style={{ color: 'var(--accent)', fontWeight: 500 }}>{log.action}</td>
                    <td>{log.source}</td>
                    <td style={{ color: log.result.includes('fail') || log.result.includes('Refused') ? 'var(--red)' : 'var(--green)' }}>
                      {log.result.length > 30 ? log.result.slice(0, 30) + '…' : log.result}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  )
}
