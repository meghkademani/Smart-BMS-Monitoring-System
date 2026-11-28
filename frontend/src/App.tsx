import { useState } from 'react'
import { useBMSData } from './hooks/useBMSData'
import { StatusCard } from './components/StatusCard'
import { SensorChart } from './components/SensorChart'
import { AlertTable } from './components/AlertTable'
import { SimControls } from './components/SimControls'
import { AgentAdviceCard } from './components/AgentAdviceCard'
import { ProtectionControls } from './components/ProtectionControls'
import { InstrumentDial } from './components/InstrumentDial'
import { HeroBattery } from './components/HeroBattery'

// ── Pure-display: local clock (re-renders via 1-s polling, no extra state) ──
function LocalTime() {
  return (
    <span className="topbar-time">
      {new Date().toLocaleTimeString('en', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
    </span>
  )
}

export default function App() {
  // ── ALL LOGIC UNCHANGED — useBMSData wiring ──────────────────────────────
  const {
    latest,
    history,
    alerts,
    advice,
    hardwareStatus,
    controlLogs,
    connected,
    toast,
    buzzerActive,
    clearToast,
    acknowledgeAlert,
    executeAction,
  } = useBMSData()

  const state    = latest?.state ?? 'NORMAL'
  const reading  = latest?.reading
  const isRelayOpen = hardwareStatus?.relay_open ?? reading?.relay_open ?? false
  const isBuzzerOn  = buzzerActive || (hardwareStatus?.buzzer_sounding ?? reading?.buzzer_on ?? false)
  // ─────────────────────────────────────────────────────────────────────────

  // Purely cosmetic display-style switcher (CSS class only, no data)
  const [displayStyle, setDisplayStyle] = useState<'classic' | 'sport' | 'progressive'>('progressive')

  return (
    <div className="bms-page">
      {/* ── Toast Notification ── */}
      {toast && (
        <div
          onClick={clearToast}
          className={`toast-banner ${toast.type === 'error' ? 'error' : 'success'}`}
        >
          <span className="toast-icon">{toast.type === 'error' ? '⚠️' : '✅'}</span>
          <span>{toast.message}</span>
        </div>
      )}

      {/* ── Glass Screen ── */}
      <div
        className="bms-screen"
        data-state={state}
        data-style={displayStyle}
      >
        {/* Ambient top glow line */}
        <div className="ambient-top" />

        <div className="bms-screen-inner">
          {/* ── Top Bar ── */}
          <div className="topbar">
            {/* Brand */}
            <div className="topbar-brand">
              <div className="topbar-brand-icon">
                <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
                  <rect x="1" y="4" width="16" height="10" rx="2" stroke="currentColor" strokeWidth="1.2" fill="none"/>
                  <rect x="17" y="7" width="1" height="4" rx="0.5" fill="currentColor"/>
                  <rect x="3" y="6" width="2.5" height="6" rx="0.8" fill="currentColor" opacity="0.7"/>
                  <rect x="6.5" y="6" width="2.5" height="6" rx="0.8" fill="currentColor" opacity="0.85"/>
                  <rect x="10" y="6" width="2.5" height="6" rx="0.8" fill="currentColor"/>
                </svg>
              </div>
              <div>
                <div className="topbar-title">Smart BMS</div>
                <div className="topbar-subtitle">EV Battery Safety Monitor</div>
              </div>
            </div>

            {/* Centre: device id + time */}
            <div className="topbar-center">
              <LocalTime />
              {reading?.device_id && (
                <span style={{ fontSize: '0.68rem', color: 'var(--text-3)', letterSpacing: '0.08em' }}>
                  {reading.device_id}
                </span>
              )}
            </div>

            {/* Right: connection, state, hw icons, style switcher */}
            <div className="topbar-right">
              {/* Display style switcher (cosmetic only) */}
              <div className="style-switcher">
                {(['classic', 'sport', 'progressive'] as const).map(s => (
                  <button
                    key={s}
                    className={`style-btn${displayStyle === s ? ' active' : ''}`}
                    onClick={() => setDisplayStyle(s)}
                  >
                    {s.charAt(0).toUpperCase() + s.slice(1)}
                  </button>
                ))}
              </div>

              {/* Hardware quick-status icons */}
              <span className={`hw-icon${isRelayOpen ? ' active' : ''}`}>
                {isRelayOpen ? '🔌 OPEN' : '🔌 OK'}
              </span>
              <span className={`hw-icon${isBuzzerOn ? ' warn-active' : ''}`}>
                {isBuzzerOn ? '🔔 ON' : '🔔'}
              </span>

              {/* Connection pill */}
              <span className={`conn-dot${connected ? ' live' : ' polling'}`}>
                {connected ? 'Live' : 'Polling'}
              </span>

              {/* State pill */}
              <span className={`state-pill ${state}`}>{state}</span>
            </div>
          </div>

          {/* ── Status Mini-Cards ── */}
          <div className="status-row">
            <StatusCard
              label="Temperature"
              value={reading?.temp_c != null ? `${reading.temp_c.toFixed(1)} °C` : '—'}
              state={reading?.temp_sensor_ok === false ? 'CRITICAL' : state}
              icon="🌡️"
            />
            <StatusCard
              label="Gas (ADC)"
              value={reading?.gas_raw != null ? String(reading.gas_raw) : '—'}
              state={state}
              icon="💨"
            />
            <StatusCard
              label="Relay"
              value={isRelayOpen ? 'OPEN' : 'CLOSED'}
              state={isRelayOpen ? 'CRITICAL' : 'NORMAL'}
              icon="🔌"
            />
            <StatusCard
              label="Buzzer"
              value={isBuzzerOn ? 'ON' : 'OFF'}
              state={isBuzzerOn ? 'WARNING' : 'NORMAL'}
              icon="🔔"
            />
            <StatusCard
              label="Device"
              value={latest?.device_online ? 'Online' : 'Offline'}
              state={latest?.device_online ? 'NORMAL' : 'CRITICAL'}
              icon="📡"
            />
            <StatusCard
              label="Alerts"
              value={String(alerts.filter(a => !a.acknowledged).length) + ' unack'}
              state={alerts.some(a => !a.acknowledged && a.severity === 'CRITICAL') ? 'CRITICAL'
                : alerts.some(a => !a.acknowledged && a.severity === 'WARNING') ? 'WARNING' : 'NORMAL'}
              icon="🚨"
            />
          </div>

          {/* ── Main Grid ── */}
          <div className="main-grid">

            {/* Instrument Cluster Row: Temp dial | Hero battery | Gas dial */}
            <div className="cluster-row">
              <InstrumentDial
                value={reading?.temp_c ?? null}
                min={-10} max={120}
                warnAt={60} critAt={80}
                label="Temperature"
                unit="°C"
                state={state}
                size={220}
              />
              <HeroBattery
                tempC={reading?.temp_c ?? null}
                gasRaw={reading?.gas_raw ?? null}
                voltage={null}
                current={null}
                soc={60}
                relayOpen={isRelayOpen}
                state={state}
              />
              <InstrumentDial
                value={reading?.gas_raw ?? null}
                min={0} max={4095}
                warnAt={3500} critAt={3900}
                label="Gas Concentration"
                unit="ADC"
                state={state}
                size={220}
              />
            </div>

            {/* AI Safety Agent & Protection Controls */}
            <div className="below-row">
              <AgentAdviceCard
                advice={advice}
                forecast={latest?.forecast ?? null}
                systemState={state}
                onExecuteAction={executeAction}
              />
              <ProtectionControls
                hardware={hardwareStatus}
                controlLogs={controlLogs}
                systemState={state}
                buzzerActive={buzzerActive}
                onExecuteAction={executeAction}
              />
            </div>

            {/* Sensor Charts */}
            <div className="below-row">
              <SensorChart
                data={history}
                dataKey="temp_c"
                label="Temperature (°C)"
                color="#f59e0b"
                warnLine={60}
                critLine={80}
              />
              <SensorChart
                data={history}
                dataKey="gas_raw"
                label="Gas ADC"
                color="#38bdf8"
                warnLine={3500}
                critLine={3900}
              />
            </div>

            {/* Alerts + Sim Controls */}
            <div className="bottom-row">
              <AlertTable alerts={alerts} onAck={acknowledgeAlert} />
              <SimControls />
            </div>
          </div>
        </div>

        {/* Ambient bottom glow line */}
        <div className="ambient-bottom" />
      </div>
    </div>
  )
}
