import { useState } from 'react'
import type { AgentAdvice, Forecast, RecommendedAction } from '../types/api'

interface Props {
  advice: AgentAdvice | null
  forecast: Forecast | null
  systemState?: string
  onExecuteAction: (action: string, percent?: number) => Promise<{ success: boolean; message: string }>
}

export function AgentAdviceCard({ advice, forecast, systemState, onExecuteAction }: Props) {
  const [actionFeedback, setActionFeedback] = useState<string | null>(null)
  const [isError, setIsError] = useState(false)
  const [loadingAction, setLoadingAction] = useState<string | null>(null)

  const riskProb = advice?.risk_probability ?? forecast?.risk_probability ?? 0
  const riskPct  = Math.round(riskProb * 100)
  const timeToCrit = advice?.time_to_critical_s ?? forecast?.time_to_critical_s

  const rawSeverity = (advice?.severity || systemState || 'NORMAL').toUpperCase()
  const severity = rawSeverity.includes('CRITICAL') ? 'CRITICAL' : rawSeverity.includes('WARNING') ? 'WARNING' : 'NORMAL'
  const isCritical = severity === 'CRITICAL' || (systemState?.toUpperCase() === 'CRITICAL')

  // Time to critical — "Now" ONLY when CRITICAL
  let timeToCritDisplay = 'Not expected'
  if (isCritical) {
    timeToCritDisplay = 'Now'
  } else if (riskProb >= 0.3 && timeToCrit != null && timeToCrit > 0) {
    timeToCritDisplay = `~${Math.round(timeToCrit)} seconds`
  }

  const riskColor = riskProb > 0.7 ? '#FF3B30' : riskProb >= 0.3 ? '#F5A623' : '#00D4FF'
  const riskGlow  = riskProb > 0.7 ? 'rgba(255,59,48,0.45)' : riskProb >= 0.3 ? 'rgba(245,166,35,0.45)' : 'rgba(0,212,255,0.4)'

  const handleApply = async (rec: RecommendedAction) => {
    if (rec.dangerous) {
      const confirmPrompt =
        rec.action === 'emergency_shutdown'
          ? 'Are you sure? This cuts all power immediately.'
          : rec.action === 'open_relay'
          ? 'Disconnect battery pack from load?'
          : `Confirm execution of high-impact action: ${rec.label}?`
      if (!window.confirm(confirmPrompt)) return
    }
    setLoadingAction(rec.id)
    setActionFeedback(null)
    const res = await onExecuteAction(rec.action)
    setLoadingAction(null)
    setIsError(!res.success)
    setActionFeedback(`${rec.label}: ${res.message}`)
    setTimeout(() => setActionFeedback(null), 5000)
  }

  const confidence = advice?.confidence?.toUpperCase() || 'HIGH'

  // SVG risk ring
  const ringR = 42
  const ringCirc = 2 * Math.PI * ringR
  const ringOffset = ringCirc * (1 - riskPct / 100)

  return (
    <div className="glass-card agent-card">
      {/* Header */}
      <div className="agent-header">
        <div className="agent-title">
          <span>🤖</span>
          <span>AI Safety Agent</span>
        </div>
        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <span className={`conf-badge ${confidence}`}>
            {confidence}
          </span>
          <span className={`state-pill ${severity}`}>{severity}</span>
        </div>
      </div>

      {/* Risk ring + time-to-critical */}
      <div style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: 16, alignItems: 'center' }}>
        {/* Animated risk ring */}
        <div className="risk-ring-wrap">
          <svg width={110} height={110} viewBox="0 0 110 110">
            <defs>
              <filter id="risk-glow" x="-40%" y="-40%" width="180%" height="180%">
                <feGaussianBlur stdDeviation="3" result="b"/>
                <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
              </filter>
            </defs>
            {/* Background ring */}
            <circle cx={55} cy={55} r={ringR} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth={8}/>
            {/* Risk fill ring */}
            <circle
              cx={55} cy={55} r={ringR}
              fill="none"
              stroke={riskColor}
              strokeWidth={8}
              strokeDasharray={ringCirc}
              strokeDashoffset={ringOffset}
              strokeLinecap="round"
              transform="rotate(-90 55 55)"
              filter="url(#risk-glow)"
              style={{ transition: 'stroke-dashoffset 500ms ease, stroke 400ms ease', boxShadow: `0 0 12px ${riskGlow}` }}
            />
            {/* Centre */}
            <text x={55} y={50} textAnchor="middle" fontFamily="'Rajdhani',monospace" fontSize={22} fontWeight={700} fill={riskColor}>{riskPct}%</text>
            <text x={55} y={66} textAnchor="middle" fontFamily="'Barlow',sans-serif" fontSize={9} fill="rgba(255,255,255,0.3)" letterSpacing="1.5">RISK</text>
          </svg>
        </div>

        {/* Time to critical */}
        <div>
          <div style={{ fontSize: '0.58rem', letterSpacing: '0.12em', textTransform: 'uppercase', color: 'var(--text-3)', marginBottom: 4 }}>Time to Critical</div>
          <div style={{
            fontFamily: "'Rajdhani', monospace",
            fontSize: isCritical ? '2rem' : '1.5rem',
            fontWeight: 700,
            color: isCritical ? '#FF3B30' : (riskProb >= 0.7 ? '#F5A623' : 'var(--text-1)'),
            textShadow: isCritical ? '0 0 16px rgba(255,59,48,0.6)' : undefined,
            transition: 'all 300ms ease',
            lineHeight: 1.1,
          }}>
            {timeToCritDisplay}
          </div>
          <div style={{ fontSize: '0.6rem', color: 'var(--text-3)', marginTop: 4 }}>
            60s ML predictive horizon
          </div>
        </div>
      </div>

      {/* Situation */}
      <div className="agent-situation">
        <div className="agent-situation-label">Current Assessment</div>
        <div className="agent-situation-text">
          {advice?.situation || (isCritical ? 'CRITICAL: Severe thermal or sensor excursion active.' : 'Evaluating battery telemetry...')}
        </div>
        <div className="agent-cause-text">
          {advice?.likely_cause || (isCritical ? 'Active thermal runaway or contactor fault.' : 'Nominal system operation.')}
        </div>
      </div>

      {/* Feedback banner */}
      {actionFeedback && (
        <div className={`feedback-bar ${isError ? 'error' : 'success'}`}>{actionFeedback}</div>
      )}

      {/* Recommended Actions */}
      <div>
        <div className="section-label">
          Recommended Actions ({advice?.recommended_actions?.length ?? 0})
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
          {(!advice?.recommended_actions || advice.recommended_actions.length === 0) ? (
            <div style={{
              padding: '12px 14px',
              borderRadius: 10,
              background: 'rgba(255,255,255,0.025)',
              border: `1px dashed ${isCritical ? 'rgba(255,59,48,0.3)' : severity === 'WARNING' ? 'rgba(245,166,35,0.3)' : 'rgba(255,255,255,0.08)'}`,
              fontSize: '0.72rem',
              color: isCritical ? '#FF3B30' : severity === 'WARNING' ? '#F5A623' : 'var(--text-3)',
              textAlign: 'center',
            }}>
              {isCritical
                ? '⚠️ Emergency state active. Battery isolated; continuous monitoring in effect.'
                : severity === 'WARNING'
                ? '⚠️ Parameters elevated. Monitoring thermal and gas trends.'
                : '✓ Battery nominal. No safety interventions recommended.'}
            </div>
          ) : (
            advice.recommended_actions.map((rec, idx) => (
              <div key={rec.id || idx} className="action-row">
                <div style={{ flex: 1 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span className="action-label">{idx + 1}. {rec.label}</span>
                    {rec.dangerous && <span className="danger-badge">Critical</span>}
                  </div>
                  <div className="action-reason">{rec.reason}</div>
                </div>
                {rec.id === 'relay_already_open' || rec.action === 'none' ? (
                  <span className="pill-btn pill-btn-done">✓ Already done</span>
                ) : (
                  <button
                    onClick={() => handleApply(rec)}
                    disabled={loadingAction === rec.id}
                    className={`pill-btn ${rec.dangerous ? 'pill-btn-danger' : 'pill-btn-primary'}`}
                    style={{ opacity: loadingAction === rec.id ? 0.5 : 1 }}
                  >
                    {loadingAction === rec.id ? 'Applying…' : 'Apply'}
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
