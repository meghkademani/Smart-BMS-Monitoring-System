import { useState, useEffect, useRef, useCallback } from 'react'
import { playBuzzerBeep } from '../utils/audio'
import type {
  Reading,
  Alert,
  LatestReadingResponse,
  WSMessage,
  AgentAdvice,
  HardwareStatus,
  ControlLog,
} from '../types/api'

const API_BASE = '/api'
const WS_URL = `ws://${window.location.hostname}:8000/ws/live`

export interface ToastInfo {
  message: string
  type: 'success' | 'error'
}

export function useBMSData() {
  const [latest, setLatest] = useState<LatestReadingResponse | null>(null)
  const [history, setHistory] = useState<Reading[]>([])
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [advice, setAdvice] = useState<AgentAdvice | null>(null)
  const [hardwareStatus, setHardwareStatus] = useState<HardwareStatus | null>(null)
  const [controlLogs, setControlLogs] = useState<ControlLog[]>([])
  const [connected, setConnected] = useState(false)
  const [toast, setToast] = useState<ToastInfo | null>(null)
  const [buzzerActive, setBuzzerActive] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)
  const toastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const buzzerTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const showToast = useCallback((message: string, type: 'success' | 'error' = 'success') => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current)
    setToast({ message, type })
    toastTimerRef.current = setTimeout(() => {
      setToast(null)
    }, 4000)
  }, [])

  const fetchLatest = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/readings/latest`)
      if (res.ok) setLatest(await res.json())
    } catch {}
  }, [])

  const fetchHistory = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/readings?minutes=10&limit=500`)
      if (res.ok) setHistory(await res.json())
    } catch {}
  }, [])

  const fetchAlerts = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/alerts?limit=50`)
      if (res.ok) setAlerts(await res.json())
    } catch {}
  }, [])

  const fetchAdvice = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/agent/advice`)
      if (res.ok) setAdvice(await res.json())
    } catch {}
  }, [])

  const fetchHardwareStatus = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/control/status`)
      if (res.ok) setHardwareStatus(await res.json())
    } catch {}
  }, [])

  const fetchControlLogs = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/control/log?limit=10`)
      if (res.ok) setControlLogs(await res.json())
    } catch {}
  }, [])

  const acknowledgeAlert = useCallback(async (id: number) => {
    try {
      await fetch(`${API_BASE}/alerts/${id}/ack`, { method: 'POST' })
      setAlerts(prev => prev.map(a => a.id === id ? { ...a, acknowledged: true } : a))
    } catch {}
  }, [])

  const executeAction = useCallback(async (action: string, percent: number = 50): Promise<{ success: boolean; message: string }> => {
    const actionNames: Record<string, string> = {
      open_relay: 'Main contactor OPENED (pack power disconnected)',
      close_relay: 'Main contactor CLOSED (power restored)',
      cut_charging: 'Charging circuit cut & isolated',
      reduce_load: `Inverter load derated by ${percent}%`,
      enable_cooling: 'Active cooling enabled (pump/fans ON)',
      sound_buzzer: 'Acoustic alarm buzzer activated',
      emergency_shutdown: 'EMERGENCY SHUTDOWN executed: all systems isolated',
    }

    try {
      const res = await fetch(`${API_BASE}/control/${action}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Api-Key': 'dev_key',
        },
        body: JSON.stringify({ percent })
      })
      const data = await res.json()

      // Trigger buzzer sound & active indicator for buzzer or emergency shutdown
      if (action === 'sound_buzzer' || action === 'emergency_shutdown') {
        playBuzzerBeep()
        setBuzzerActive(true)
        if (buzzerTimerRef.current) clearTimeout(buzzerTimerRef.current)
        buzzerTimerRef.current = setTimeout(() => {
          setBuzzerActive(false)
        }, 5000)
      }

      // Immediately refresh all states after control action execution
      await Promise.all([
        fetchHardwareStatus(),
        fetchControlLogs(),
        fetchAdvice(),
        fetchLatest()
      ])

      if (!res.ok) {
        const errorMsg = data.detail || 'Control action refused or failed'
        showToast(errorMsg, 'error')
        return { success: false, message: errorMsg }
      }

      const successMsg = data.result || actionNames[action] || 'Executed successfully'
      showToast(successMsg, 'success')
      return { success: true, message: successMsg }
    } catch (err: unknown) {
      const errorMsg = err instanceof Error ? err.message : 'Network error'
      showToast(errorMsg, 'error')
      return { success: false, message: errorMsg }
    }
  }, [fetchHardwareStatus, fetchControlLogs, fetchAdvice, fetchLatest, showToast])

  useEffect(() => {
    fetchLatest()
    fetchHistory()
    fetchAlerts()
    fetchAdvice()
    fetchHardwareStatus()
    fetchControlLogs()

    // Connect WebSocket
    const connectWS = () => {
      const ws = new WebSocket(WS_URL)
      wsRef.current = ws

      ws.onopen = () => setConnected(true)
      ws.onclose = () => {
        setConnected(false)
        setTimeout(connectWS, 2000) // reconnect
      }
      ws.onerror = () => ws.close()

      ws.onmessage = (event) => {
        try {
          const msg: WSMessage = JSON.parse(event.data)
          if (msg.type === 'reading') {
            const r = msg.payload as any
            const sState = r.state || r.server_state || 'NORMAL'
            const readingItem: Reading = {
              id: r.id,
              device_id: r.device_id,
              ts_utc: r.ts_utc,
              uptime_ms: r.uptime_ms || 0,
              temp_c: r.temp_c,
              gas_raw: r.gas_raw,
              temp_sensor_ok: r.temp_sensor_ok ?? true,
              device_state: r.device_state || sState,
              server_state: sState,
              relay_open: r.relay_open ?? false,
              buzzer_on: r.buzzer_on ?? false,
            }
            setLatest(prev => ({
              reading: readingItem,
              state: sState,
              forecast: r.forecast || prev?.forecast || null,
              device_online: true
            }))
            setHistory(prev => {
              if (prev.length > 0 && prev[prev.length - 1].id === readingItem.id) {
                return prev
              }
              return [...prev.slice(-499), readingItem]
            })
            fetchAdvice()
            fetchHardwareStatus()
          } else if (msg.type === 'alert') {
            fetchAlerts()
            fetchAdvice()
          }
        } catch {}
      }
    }

    connectWS()

    // High frequency 1s polling interval to match reading cadence
    const poll = setInterval(() => {
      fetchLatest()
      fetchAdvice()
      fetchHardwareStatus()
      if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
        fetchHistory()
      }
      fetchControlLogs()
    }, 1000)

    return () => {
      clearInterval(poll)
      wsRef.current?.close()
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current)
      if (buzzerTimerRef.current) clearTimeout(buzzerTimerRef.current)
    }
  }, [fetchLatest, fetchHistory, fetchAlerts, fetchAdvice, fetchHardwareStatus, fetchControlLogs])

  return {
    latest,
    history,
    alerts,
    advice,
    hardwareStatus,
    controlLogs,
    connected,
    toast,
    buzzerActive,
    clearToast: () => setToast(null),
    acknowledgeAlert,
    executeAction,
    refreshHardware: fetchHardwareStatus,
  }
}
