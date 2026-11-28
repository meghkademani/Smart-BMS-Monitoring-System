/**
 * Audio synthesis utility for BMS alarm sound.
 * Uses Web Audio API without requiring external audio assets.
 */

export function playBuzzerBeep() {
  try {
    const AudioContextClass =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext

    if (!AudioContextClass) return

    const ctx = new AudioContextClass()

    // Resume if suspended (browser autoplay policy)
    if (ctx.state === 'suspended') {
      ctx.resume().catch(() => {})
    }

    const now = ctx.currentTime

    // Synthesize an alert pattern: 2 crisp warning beeps
    const createBeep = (startTime: number, duration: number, freq: number) => {
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()

      osc.type = 'square'
      osc.frequency.setValueAtTime(freq, startTime)

      gain.gain.setValueAtTime(0.2, startTime)
      gain.gain.exponentialRampToValueAtTime(0.001, startTime + duration)

      osc.connect(gain)
      gain.connect(ctx.destination)

      osc.start(startTime)
      osc.stop(startTime + duration)
    }

    createBeep(now, 0.12, 880)
    createBeep(now + 0.15, 0.15, 880)
  } catch (e) {
    // Graceful fallback if Web Audio is unsupported or restricted
    console.warn('Web Audio buzzer playback error:', e)
  }
}
