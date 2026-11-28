import type { StateEnum } from '../types/api'

interface Props {
  tempC:       number | null
  gasRaw:      number | null
  voltage:     number | null
  current:     number | null
  soc:         number | null
  relayOpen:   boolean
  state:       StateEnum
}

function stateCellColor(state: StateEnum): string {
  if (state === 'CRITICAL') return '#FF3B30'
  if (state === 'WARNING')  return '#F5A623'
  return '#00D4FF'
}

function cellOpacity(i: number, totalOn: number): number {
  if (i < totalOn) return 0.85
  return 0.08
}

export function HeroBattery({ tempC, gasRaw: _gasRaw, voltage, current, soc, relayOpen, state }: Props) {
  const accent = stateCellColor(state)
  const totalCells = 12
  const socPct = soc ?? 0
  const activeCells = Math.round((socPct / 100) * totalCells)

  const cellW = 28
  const cellH = 50
  const cellGap = 5
  const packPad = 14
  const packW = totalCells * (cellW + cellGap) - cellGap + packPad * 2
  const packH = cellH + packPad * 2 + 20
  const svgW = packW + 60
  const svgH = packH + 60

  return (
    <div className="hero-battery-wrap glass-card">
      <div className="section-label">Battery Pack</div>

      <svg
        width="100%"
        viewBox={`0 0 ${svgW} ${svgH}`}
        style={{ maxWidth: 520, overflow: 'visible' }}
        aria-label="Battery pack visual"
      >
        <defs>
          <filter id="cell-glow" x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="3" result="blur"/>
            <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
          </filter>
          <linearGradient id="pack-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="rgba(255,255,255,0.08)"/>
            <stop offset="100%" stopColor="rgba(255,255,255,0.02)"/>
          </linearGradient>
          <linearGradient id={`cell-grad-${state}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={accent} stopOpacity="1"/>
            <stop offset="100%" stopColor={accent} stopOpacity="0.5"/>
          </linearGradient>
        </defs>

        {/* Pack outer body */}
        <rect
          x={30} y={20}
          width={packW} height={packH}
          rx={12} ry={12}
          fill="url(#pack-grad)"
          stroke={relayOpen ? '#FF3B30' : accent}
          strokeWidth={1.5}
          strokeOpacity={relayOpen ? 0.9 : 0.4}
        />

        {/* Pack positive terminal */}
        <rect x={30 + packW} y={20 + packH / 2 - 8} width={8} height={16} rx={3} fill="rgba(255,255,255,0.15)" stroke="rgba(255,255,255,0.2)" strokeWidth={1}/>

        {/* Top reflection line */}
        <rect x={34} y={21} width={packW - 8} height={1} rx={1} fill="rgba(255,255,255,0.12)"/>

        {/* Cell modules */}
        {Array.from({ length: totalCells }).map((_, i) => {
          const isActive = i < activeCells
          const cx = 30 + packPad + i * (cellW + cellGap)
          const cy = 20 + packPad + 10
          const opacity = cellOpacity(i, activeCells)
          return (
            <g key={i}>
              <rect
                x={cx} y={cy}
                width={cellW} height={cellH}
                rx={4}
                fill={isActive ? `url(#cell-grad-${state})` : 'rgba(255,255,255,0.04)'}
                stroke={isActive ? accent : 'rgba(255,255,255,0.1)'}
                strokeWidth={1}
                opacity={opacity}
                filter={isActive ? 'url(#cell-glow)' : undefined}
                style={{ transition: 'fill 400ms ease, opacity 400ms ease' }}
              />
              {/* Cell top highlight */}
              {isActive && (
                <rect x={cx + 3} y={cy + 3} width={cellW - 6} height={3} rx={1.5}
                  fill="rgba(255,255,255,0.3)" opacity={0.5}/>
              )}
            </g>
          )
        })}

        {/* SOC text overlay */}
        <text
          x={30 + packW / 2} y={20 + packH / 2 + 2}
          textAnchor="middle" dominantBaseline="middle"
          fontFamily="'Rajdhani', monospace"
          fontSize={28} fontWeight={700}
          fill={accent}
          style={{ filter: `drop-shadow(0 0 8px ${accent}80)`, transition: 'fill 400ms ease' }}
        >
          {socPct.toFixed(0)}%
        </text>
        <text
          x={30 + packW / 2} y={20 + packH / 2 + 20}
          textAnchor="middle"
          fontFamily="'Barlow', sans-serif"
          fontSize={9} letterSpacing="2"
          fill="rgba(255,255,255,0.4)"
          style={{ textTransform: 'uppercase' }}
        >
          STATE OF CHARGE
        </text>

        {/* Relay status indicator */}
        <g transform={`translate(${svgW - 44}, ${svgH - 32})`}>
          <circle cx={12} cy={12} r={11}
            fill={relayOpen ? 'rgba(255,59,48,0.12)' : 'rgba(0,212,255,0.08)'}
            stroke={relayOpen ? '#FF3B30' : '#00D4FF'}
            strokeWidth={1.2}
          />
          <text x={12} y={16} textAnchor="middle" fontSize={12}>{relayOpen ? '⚡' : '🔗'}</text>
        </g>

        {/* Floor reflection */}
        <rect
          x={30} y={20 + packH + 1}
          width={packW} height={packH * 0.3}
          rx={12}
          fill="url(#pack-grad)"
          transform={`scale(1,-0.25) translate(0,${-(20 + packH) * 2 - packH * 2})`}
          opacity={0.08}
        />

        {/* Stats below pack */}
        {[
          { label: 'V', value: voltage != null ? voltage.toFixed(2) : '—', x: 30 + packW * 0.2 },
          { label: 'A', value: current != null ? current.toFixed(1) : '—', x: 30 + packW * 0.5 },
          { label: '°C', value: tempC != null ? tempC.toFixed(1) : '—',  x: 30 + packW * 0.8 },
        ].map(({ label, value, x }) => (
          <g key={label} transform={`translate(${x}, ${20 + packH + 18})`}>
            <text textAnchor="middle" fontFamily="'Rajdhani',monospace" fontSize={16} fontWeight={600} fill="rgba(255,255,255,0.75)">{value}</text>
            <text y={16} textAnchor="middle" fontFamily="'Barlow',sans-serif" fontSize={9} fill="rgba(255,255,255,0.3)" letterSpacing="1">{label}</text>
          </g>
        ))}
      </svg>

      {/* Relay open warning */}
      {relayOpen && (
        <div style={{ fontSize: '0.68rem', color: '#FF3B30', letterSpacing: '0.08em', textTransform: 'uppercase', fontWeight: 600, opacity: 0.9 }}>
          ⚠ RELAY OPEN — PACK ISOLATED
        </div>
      )}
    </div>
  )
}
