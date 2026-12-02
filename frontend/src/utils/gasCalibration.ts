// Display-only gas ADC <-> CH4 ppm calibration table
// Must match backend/app/simulator.py calibration constants identically.

export const GAS_ADC_ZERO = 0
export const GAS_ADC_BASE = 1950
export const GAS_ADC_WARN = 3500
export const GAS_ADC_CRIT = 3900
export const GAS_ADC_FULL = 4095

export const GAS_PPM_ZERO = 0
export const GAS_PPM_BASE = 6000
export const GAS_PPM_WARN = 16000
export const GAS_PPM_CRIT = 25000
export const GAS_PPM_FULL = 42000

const CALIBRATION_POINTS: ReadonlyArray<[number, number]> = [
  [GAS_ADC_ZERO, GAS_PPM_ZERO],
  [GAS_ADC_BASE, GAS_PPM_BASE],
  [GAS_ADC_WARN, GAS_PPM_WARN],
  [GAS_ADC_CRIT, GAS_PPM_CRIT],
  [GAS_ADC_FULL, GAS_PPM_FULL],
]

export function adcToPpm(adc: number): number {
  if (adc <= GAS_ADC_ZERO) return GAS_PPM_ZERO
  if (adc >= GAS_ADC_FULL) return GAS_PPM_FULL
  for (let i = 0; i < CALIBRATION_POINTS.length - 1; i++) {
    const [a0, p0] = CALIBRATION_POINTS[i]
    const [a1, p1] = CALIBRATION_POINTS[i + 1]
    if (adc >= a0 && adc <= a1) {
      return p0 + ((adc - a0) * (p1 - p0)) / (a1 - a0)
    }
  }
  return GAS_PPM_BASE
}
