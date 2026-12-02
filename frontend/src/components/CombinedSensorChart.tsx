import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ReferenceDot,
  ResponsiveContainer,
} from 'recharts'
import type { Reading } from '../types/api'
import { adcToPpm, GAS_PPM_WARN, GAS_PPM_CRIT } from '../utils/gasCalibration'

const COMBINED_CHART_POINTS = 240
const TEMP_WARN_C = 60
const TEMP_CRIT_C = 80

interface Props {
  data: Reading[]
}

export function CombinedSensorChart({ data }: Props) {
  const sliced = data.slice(-COMBINED_CHART_POINTS)
  const chartData = sliced.map((r) => ({
    t: new Date(r.ts_utc).toLocaleTimeString('en', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    }),
    tsMs: new Date(r.ts_utc).getTime(),
    temp: r.temp_c,
    ch4: r.gas_raw != null ? Math.round(adcToPpm(r.gas_raw)) : null,
  }))

  const maxTemp = chartData.reduce(
    (mx, d) => (d.temp != null && d.temp > mx ? d.temp : mx),
    0
  )
  const tempDomainMax = maxTemp > 80 ? 100 : 80
  const tempTicks = maxTemp > 80 ? [0, 20, 40, 60, 80, 100] : [0, 20, 40, 60, 80]

  const tickInterval = chartData.length > 10 ? Math.floor(chartData.length / 6) : 1

  // Early-warning markers from plotted points only
  const firstGasWarnIdx = chartData.findIndex((d) => d.ch4 != null && d.ch4 >= GAS_PPM_WARN)
  const firstTempWarnIdx = chartData.findIndex((d) => d.temp != null && d.temp >= TEMP_WARN_C)

  const gasWarnPt = firstGasWarnIdx >= 0 ? chartData[firstGasWarnIdx] : null
  const tempWarnPt = firstTempWarnIdx >= 0 ? chartData[firstTempWarnIdx] : null

  const leadSeconds =
    gasWarnPt && tempWarnPt && firstGasWarnIdx <= firstTempWarnIdx
      ? Math.max(0, Math.round((tempWarnPt.tsMs - gasWarnPt.tsMs) / 1000))
      : null

  return (
    <div className="glass-card chart-card" style={{ width: '100%' }}>
      <div className="chart-card-header" style={{ flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <span className="chart-title">THERMAL RUNAWAY - TEMPERATURE AND CH4</span>
          {leadSeconds != null && (
            <span
              style={{
                fontSize: '0.65rem',
                fontWeight: 600,
                letterSpacing: '0.06em',
                color: '#2ecc71',
                background: 'rgba(46, 204, 113, 0.12)',
                border: '1px solid rgba(46, 204, 113, 0.35)',
                borderRadius: 999,
                padding: '2px 10px',
              }}
            >
              Gas warned {leadSeconds} s earlier
            </span>
          )}
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 16, fontSize: '0.72rem' }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: '#ff4d4d', fontWeight: 500 }}>
            <span style={{ width: 14, height: 2, background: '#ff4d4d', display: 'inline-block' }} />
            Temperature
          </span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: '#2ecc71', fontWeight: 500 }}>
            <span style={{ width: 14, height: 2, background: '#2ecc71', display: 'inline-block' }} />
            CH4
          </span>
        </div>
      </div>

      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={chartData} margin={{ top: 10, right: 24, left: 4, bottom: 4 }}>
          <CartesianGrid strokeDasharray="2 4" stroke="rgba(255,255,255,0.06)" />
          <XAxis
            dataKey="t"
            tick={{ fontSize: 10, fill: 'rgba(255,255,255,0.45)', fontFamily: 'Barlow, sans-serif' }}
            interval={tickInterval}
            axisLine={{ stroke: 'rgba(255,255,255,0.1)' }}
            tickLine={false}
          />
          <YAxis
            yAxisId="temp"
            orientation="left"
            domain={[0, tempDomainMax]}
            ticks={tempTicks}
            tick={{ fontSize: 10, fill: '#ff4d4d', fontFamily: 'Barlow, sans-serif' }}
            axisLine={{ stroke: 'rgba(255, 77, 77, 0.4)' }}
            tickLine={false}
            label={{
              value: 'Temperature (°C)',
              angle: -90,
              position: 'insideLeft',
              fill: '#ff4d4d',
              fontSize: 10,
              fontFamily: 'Barlow, sans-serif',
            }}
          />
          <YAxis
            yAxisId="gas"
            orientation="right"
            domain={[0, 45000]}
            ticks={[0, 10000, 20000, 30000, 40000]}
            tick={{ fontSize: 10, fill: '#2ecc71', fontFamily: 'Barlow, sans-serif' }}
            axisLine={{ stroke: 'rgba(46, 204, 113, 0.4)' }}
            tickLine={false}
            label={{
              value: 'Concentration (ppm)',
              angle: 90,
              position: 'insideRight',
              fill: '#2ecc71',
              fontSize: 10,
              fontFamily: 'Barlow, sans-serif',
            }}
          />
          <Tooltip
            contentStyle={{
              background: 'rgba(7,9,13,0.95)',
              border: '1px solid rgba(255,255,255,0.12)',
              borderRadius: '10px',
              fontSize: '0.75rem',
              backdropFilter: 'blur(16px)',
            }}
            labelStyle={{ color: 'rgba(255,255,255,0.55)', fontSize: '0.68rem' }}
          />

          {/* Temperature WARN & CRIT reference lines */}
          <ReferenceLine
            yAxisId="temp"
            y={TEMP_WARN_C}
            stroke="#ff9999"
            strokeDasharray="2 3"
            strokeOpacity={0.8}
            label={{ value: 'WARN 60°C', position: 'insideTopLeft', fill: '#ff9999', fontSize: 9 }}
          />
          <ReferenceLine
            yAxisId="temp"
            y={TEMP_CRIT_C}
            stroke="#ff4d4d"
            strokeDasharray="5 3"
            strokeOpacity={0.75}
            label={{ value: 'CRIT 80°C', position: 'insideTopLeft', fill: '#ff4d4d', fontSize: 9 }}
          />

          {/* CH4 WARN & CRIT reference lines */}
          <ReferenceLine
            yAxisId="gas"
            y={GAS_PPM_WARN}
            stroke="rgba(46, 204, 113, 0.6)"
            strokeDasharray="4 3"
            label={{ value: 'WARN 16k', position: 'insideTopRight', fill: '#2ecc71', fontSize: 9 }}
          />
          <ReferenceLine
            yAxisId="gas"
            y={GAS_PPM_CRIT}
            stroke="rgba(46, 204, 113, 0.9)"
            strokeDasharray="4 3"
            label={{ value: 'CRIT 25k', position: 'insideTopRight', fill: '#2ecc71', fontSize: 9 }}
          />

          {/* Early-warning vertical dashed lines & dots */}
          {gasWarnPt && (
            <ReferenceLine
              yAxisId="gas"
              x={gasWarnPt.t}
              stroke="#2ecc71"
              strokeDasharray="3 3"
              strokeOpacity={0.65}
            />
          )}
          {tempWarnPt && (
            <ReferenceLine
              yAxisId="temp"
              x={tempWarnPt.t}
              stroke="#ff4d4d"
              strokeDasharray="3 3"
              strokeOpacity={0.65}
            />
          )}

          <Line
            yAxisId="temp"
            type="monotone"
            dataKey="temp"
            name="Temperature (°C)"
            stroke="#ff4d4d"
            dot={false}
            strokeWidth={2}
            isAnimationActive={false}
          />
          <Line
            yAxisId="gas"
            type="monotone"
            dataKey="ch4"
            name="CH4 (ppm)"
            stroke="#2ecc71"
            dot={false}
            strokeWidth={2}
            isAnimationActive={false}
          />

          {gasWarnPt && gasWarnPt.ch4 != null && (
            <ReferenceDot
              yAxisId="gas"
              x={gasWarnPt.t}
              y={gasWarnPt.ch4}
              r={5}
              fill="#2ecc71"
              stroke="#07090d"
              strokeWidth={1.5}
            />
          )}
          {tempWarnPt && tempWarnPt.temp != null && (
            <ReferenceDot
              yAxisId="temp"
              x={tempWarnPt.t}
              y={tempWarnPt.temp}
              r={5}
              fill="#ff4d4d"
              stroke="#07090d"
              strokeWidth={1.5}
            />
          )}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
