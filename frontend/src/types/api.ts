// API types matching the backend schemas

export type StateEnum = 'NORMAL' | 'WARNING' | 'CRITICAL'
export type SeverityEnum = 'INFO' | 'WARNING' | 'CRITICAL'
export type AlertTypeEnum =
  | 'STATE_CHANGE'
  | 'THRESHOLD_WARNING'
  | 'THRESHOLD_CRITICAL'
  | 'PREDICTED_CRITICAL'
  | 'RAPID_RISE'
  | 'SENSOR_DISCONNECTED'
  | 'DEVICE_OFFLINE'
  | 'STATE_MISMATCH'
  | 'RELAY_OPENED'

export interface Reading {
  id: number
  device_id: string
  ts_utc: string
  uptime_ms: number
  temp_c: number | null
  gas_raw: number
  temp_sensor_ok: boolean
  device_state: StateEnum
  server_state: StateEnum
  relay_open: boolean
  buzzer_on: boolean
}

export interface Alert {
  id: number
  ts_utc: string
  device_id: string
  type: AlertTypeEnum
  severity: SeverityEnum
  sensor: string | null
  value: number | null
  threshold: number | null
  message: string
  acknowledged: boolean
  acknowledged_at: string | null
}

export interface Forecast {
  status: string
  temp_forecast?: number[] | null
  gas_forecast?: number[] | null
  risk_probability?: number | null
  predicted_state?: string | null
  time_to_critical_s?: number | null
  confidence?: string | null
  top_factors?: string[] | null
}

export interface LatestReadingResponse {
  reading: Reading | null
  state: StateEnum
  forecast: Forecast | null
  device_online: boolean
}

export interface RecommendedAction {
  id: string
  action: string
  label: string
  reason: string
  dangerous: boolean
}

export interface AgentAdvice {
  situation: string
  likely_cause: string
  severity: StateEnum
  recommended_actions: RecommendedAction[]
  confidence: string
  risk_probability?: number | null
  time_to_critical_s?: number | null
}

export interface HardwareStatus {
  relay_open: boolean
  charging_cut: boolean
  load_reduction_pct: number
  cooling_enabled: boolean
  buzzer_sounding: boolean
  emergency_stopped: boolean
  mode: string
}

export interface ControlLog {
  id: number
  ts_utc: string
  action: string
  source: string
  result: string
  temp_c: number | null
  gas_raw: number | null
  state: string | null
}

export interface HealthResponse {
  status: string
  database_ok: boolean
  model_loaded: boolean
  last_reading_age_seconds: number | null
  device_online: boolean
  device_id: string | null
}

export interface WSMessage {
  type: 'reading' | 'alert' | 'forecast' | 'device_status'
  payload: Record<string, unknown>
}
