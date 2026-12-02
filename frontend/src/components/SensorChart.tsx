import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ReferenceLine, ResponsiveContainer
} from 'recharts'
import type { Reading } from '../types/api'

interface Props {
  data: Reading[]
  dataKey: keyof Reading
  label: string
  color: string
  warnLine?: number
  critLine?: number
  transformValue?: (v: number) => number
  yDomain?: [number, number]
}

export function SensorChart({ data, dataKey, label, color, warnLine, critLine, transformValue, yDomain }: Props) {
  const chartData = data.slice(-120).map(r => {
    const raw = r[dataKey] as number
    return {
      t: new Date(r.ts_utc).toLocaleTimeString('en', { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
      v: raw != null && transformValue ? Math.round(transformValue(raw)) : raw,
    }
  })

  // Ensure evenly spaced X-axis time ticks without irregular skips
  const tickInterval = chartData.length > 10 ? Math.floor(chartData.length / 5) : 1

  return (
    <div className="glass-card chart-card">
      <div className="chart-card-header">
        <span className="chart-title">{label}</span>
        <span style={{ fontSize: '0.6rem', color: 'var(--text-3)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>
          {chartData.length} pts
        </span>
      </div>
      <ResponsiveContainer width="100%" height={180}>
        <LineChart data={chartData} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
          <CartesianGrid strokeDasharray="2 4" stroke="rgba(255,255,255,0.05)" />
          <XAxis
            dataKey="t"
            tick={{ fontSize: 9, fill: 'rgba(255,255,255,0.3)', fontFamily: 'Barlow, sans-serif' }}
            interval={tickInterval}
            axisLine={{ stroke: 'rgba(255,255,255,0.08)' }}
            tickLine={false}
          />
          <YAxis
            domain={yDomain}
            tick={{ fontSize: 9, fill: 'rgba(255,255,255,0.3)', fontFamily: 'Barlow, sans-serif' }}
            axisLine={{ stroke: 'rgba(255,255,255,0.08)' }}
            tickLine={false}
          />
          <Tooltip
            contentStyle={{
              background: 'rgba(7,9,13,0.95)',
              border: '1px solid rgba(255,255,255,0.1)',
              borderRadius: '10px',
              fontSize: '0.75rem',
              backdropFilter: 'blur(16px)',
            }}
            itemStyle={{ color: color }}
            labelStyle={{ color: 'rgba(255,255,255,0.4)', fontSize: '0.65rem' }}
          />
          {warnLine !== undefined && (
            <ReferenceLine
              y={warnLine}
              stroke="#F5A623"
              strokeDasharray="4 3"
              strokeOpacity={0.7}
              label={{ value: 'WARN', fill: '#F5A623', fontSize: 8, fontFamily: 'Barlow, sans-serif' }}
            />
          )}
          {critLine !== undefined && (
            <ReferenceLine
              y={critLine}
              stroke="#FF3B30"
              strokeDasharray="4 3"
              strokeOpacity={0.7}
              label={{ value: 'CRIT', fill: '#FF3B30', fontSize: 8, fontFamily: 'Barlow, sans-serif' }}
            />
          )}
          <Line
            type="monotone"
            dataKey="v"
            stroke={color}
            dot={false}
            strokeWidth={2}
            isAnimationActive={false}
            style={{ filter: `drop-shadow(0 0 4px ${color}80)` }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
