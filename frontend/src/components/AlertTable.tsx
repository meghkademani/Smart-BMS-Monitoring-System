import type { Alert } from '../types/api'

interface Props {
  alerts: Alert[]
  onAck: (id: number) => void
}

const sevColor: Record<string, string> = {
  INFO:     '#00D4FF',
  WARNING:  '#F5A623',
  CRITICAL: '#FF3B30',
}

export function AlertTable({ alerts, onAck }: Props) {
  return (
    <div className="glass-card alerts-card">
      <div className="section-label">
        Alerts ({alerts.filter(a => !a.acknowledged).length} unacknowledged)
      </div>
      <div className="alerts-scroll">
        {alerts.length === 0 ? (
          <div className="alerts-empty">No alerts</div>
        ) : (
          [...alerts].reverse().map(alert => (
            <div key={alert.id} className={`alert-row${alert.acknowledged ? ' acked' : ''}`}>
              <div
                className={`alert-strip ${alert.severity}`}
                style={{ background: sevColor[alert.severity] }}
              />
              <div className="alert-body">
                <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                  <span className="alert-time">{new Date(alert.ts_utc).toLocaleTimeString()}</span>
                  <span
                    className={`alert-severity-badge ${alert.severity}`}
                    style={{ color: sevColor[alert.severity] }}
                  >
                    {alert.severity}
                  </span>
                </div>
                <div className="alert-message">{alert.message}</div>
              </div>
              {!alert.acknowledged && (
                <button onClick={() => onAck(alert.id)} className="alert-ack-btn">
                  Ack
                </button>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  )
}
