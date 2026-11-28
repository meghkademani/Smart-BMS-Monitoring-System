import { useEffect, useRef } from 'react'
import type { StateEnum } from '../types/api'

interface DialProps {
  value: number | null
  min: number
  max: number
  warnAt: number
  critAt: number
  label: string
  unit: string
  state: StateEnum
  size?: number
}

function getDialColor(value: number | null, warnAt: number, critAt: number): string {
  if (value == null) return 'rgba(255,255,255,0.3)'
  if (value >= critAt) return '#FF3B30'
  if (value >= warnAt) return '#F5A623'
  return '#00D4FF'
}

function polarToXY(cx: number, cy: number, r: number, angleDeg: number) {
  const rad = ((angleDeg - 90) * Math.PI) / 180
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) }
}

function describeArc(cx: number, cy: number, r: number, startDeg: number, endDeg: number): string {
  const start = polarToXY(cx, cy, r, startDeg)
  const end   = polarToXY(cx, cy, r, endDeg)
  const large = endDeg - startDeg > 180 ? 1 : 0
  return `M ${start.x} ${start.y} A ${r} ${r} 0 ${large} 1 ${end.x} ${end.y}`
}

export function InstrumentDial({ value, min, max, warnAt, critAt, label, unit, state: _state, size = 220 }: DialProps) {
  const prevValueRef = useRef<number | null>(null)
  const arcRef = useRef<SVGPathElement | null>(null)

  const cx = size / 2
  const cy = size / 2
  const r  = size * 0.38

  const startDeg = -135
  const endDeg   = 135
  const totalDeg = endDeg - startDeg

  // Map value to angle
  const safeVal = value ?? min
  const pct = Math.min(1, Math.max(0, (safeVal - min) / (max - min)))
  const valueDeg = startDeg + pct * totalDeg

  // Zone angles
  const warnPct = (warnAt - min) / (max - min)
  const critPct = (critAt - min) / (max - min)
  const warnDeg = startDeg + warnPct * totalDeg
  const critDeg = startDeg + critPct * totalDeg

  const color = getDialColor(value, warnAt, critAt)
  const trackR = r + size * 0.045

  // Tick marks
  const tickCount = 10
  const ticks: { deg: number; long: boolean }[] = []
  for (let i = 0; i <= tickCount * 2; i++) {
    const deg = startDeg + (i / (tickCount * 2)) * totalDeg
    ticks.push({ deg, long: i % 2 === 0 })
  }

  // Startup sweep animation on mount
  useEffect(() => {
    const el = arcRef.current
    if (!el) return
    const len = el.getTotalLength?.() ?? 300
    el.style.strokeDasharray = `${len}`
    el.style.strokeDashoffset = `${len}`
    el.style.transition = 'none'
    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        el.style.transition = 'stroke-dashoffset 800ms cubic-bezier(0.25,0.46,0.45,0.94)'
        el.style.strokeDashoffset = '0'
      })
    })
    prevValueRef.current = value
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const bgArc   = describeArc(cx, cy, r, startDeg, endDeg)
  const fillArc = valueDeg > startDeg ? describeArc(cx, cy, r, startDeg, valueDeg) : ''
  const warnArc = warnDeg < endDeg   ? describeArc(cx, cy, trackR, warnDeg, Math.min(critDeg, endDeg)) : ''
  const critArc = critDeg < endDeg   ? describeArc(cx, cy, trackR, critDeg, endDeg) : ''

  const svgId = label.replace(/\s+/g, '-').toLowerCase()

  return (
    <div className="dial-wrap glass-card" style={{ minWidth: size }}>
      <div className="dial-label">{label}</div>
      <div className="dial-svg-container" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} style={{ overflow: 'visible' }}>
          <defs>
            <filter id={`glow-${svgId}`} x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="3" result="blur"/>
              <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
            </filter>
            <linearGradient id={`fill-grad-${svgId}`} x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity="0.6"/>
              <stop offset="100%" stopColor={color} stopOpacity="1"/>
            </linearGradient>
          </defs>

          {/* Outer zone rings: warn + crit */}
          {warnArc && (
            <path d={warnArc} stroke="#F5A623" strokeWidth={size * 0.018} fill="none" strokeOpacity="0.5" strokeLinecap="round"/>
          )}
          {critArc && (
            <path d={critArc} stroke="#FF3B30" strokeWidth={size * 0.018} fill="none" strokeOpacity="0.5" strokeLinecap="round"/>
          )}

          {/* Background arc track */}
          <path d={bgArc} stroke="rgba(255,255,255,0.08)" strokeWidth={size * 0.025} fill="none" strokeLinecap="round"/>

          {/* Tick marks */}
          {ticks.map(({ deg, long }, i) => {
            const inner = polarToXY(cx, cy, r - (long ? size * 0.065 : size * 0.038), deg)
            const outer = polarToXY(cx, cy, r - size * 0.012, deg)
            return (
              <line
                key={i}
                x1={inner.x} y1={inner.y}
                x2={outer.x} y2={outer.y}
                stroke={long ? 'rgba(255,255,255,0.35)' : 'rgba(255,255,255,0.15)'}
                strokeWidth={long ? 1.5 : 0.8}
                strokeLinecap="round"
              />
            )
          })}

          {/* Filled value arc */}
          {fillArc && (
            <path
              ref={arcRef}
              d={fillArc}
              stroke={`url(#fill-grad-${svgId})`}
              strokeWidth={size * 0.025}
              fill="none"
              strokeLinecap="round"
              filter={`url(#glow-${svgId})`}
              style={{ transition: 'stroke 300ms ease' }}
            />
          )}

          {/* Needle endpoint dot */}
          {value != null && (() => {
            const pt = polarToXY(cx, cy, r, valueDeg)
            return (
              <circle
                cx={pt.x} cy={pt.y} r={size * 0.022}
                fill={color}
                style={{ filter: `drop-shadow(0 0 ${size * 0.03}px ${color})`, transition: 'all 300ms ease' }}
              />
            )
          })()}
        </svg>

        {/* Centre value overlay */}
        <div className="dial-center-text">
          <span className="dial-value" style={{ color, textShadow: `0 0 20px ${color}60`, transition: 'color 300ms ease, text-shadow 300ms ease' }}>
            {value != null ? (Number.isInteger(value) ? value : value.toFixed(1)) : '—'}
          </span>
          <span className="dial-unit">{unit}</span>
        </div>
      </div>
    </div>
  )
}
