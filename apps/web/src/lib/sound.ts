type Cue = 'move' | 'link' | 'seal' | 'dispute' | 'tap'
let audio: AudioContext | null = null
let enabled = true
export function soundSetting(on: boolean) {
  enabled = on
  if (typeof window !== 'undefined')
    try {
      window.localStorage.setItem('ae-sound', on ? '1' : '0')
    } catch {}
}
export function soundEnabled() {
  try {
    return window.localStorage.getItem('ae-sound') !== '0'
  } catch {
    return true
  }
}
export function play(cue: Cue) {
  if (!enabled || typeof window === 'undefined' || !window.AudioContext) return
  try {
    audio ||= new AudioContext()
    if (audio.state === 'suspended') void audio.resume().catch(() => {})
    const ac = audio
    const ring = (freq: number, delay: number, duration: number, gain: number, trail = 1) => {
      const t = ac.currentTime + delay,
        o = ac.createOscillator(),
        g = ac.createGain()
      o.frequency.setValueAtTime(freq, t)
      o.frequency.exponentialRampToValueAtTime(freq * trail, t + duration)
      g.gain.setValueAtTime(0.0001, t)
      g.gain.exponentialRampToValueAtTime(gain, t + 0.019)
      g.gain.exponentialRampToValueAtTime(0.0001, t + duration)
      o.connect(g)
      g.connect(ac.destination)
      o.start(t)
      o.stop(t + duration + 0.01)
      o.onended = () => {
        o.disconnect()
        g.disconnect()
      }
    }
    if (cue === 'seal') {
      ring(132, 0, 0.65, 0.065, 0.52)
      ring(391, 0.035, 0.68, 0.017)
      navigator.vibrate?.(28)
    }
    if (cue === 'link') {
      ring(594, 0, 0.48, 0.024)
      ring(886, 0.045, 0.39, 0.014)
      ring(1212, 0.05, 0.3, 0.009)
    }
    if (cue === 'dispute') {
      ring(512, 0, 0.17, 0.021, 0.93)
      ring(385, 0.12, 0.32, 0.017, 1.15)
    }
    if (cue === 'tap') ring(820, 0, 0.16, 0.012)
    if (cue === 'move') {
      ring(247, 0, 0.48, 0.016, 1.58)
      const b = ac.createBuffer(1, Math.ceil(0.4 * ac.sampleRate), ac.sampleRate),
        v = b.getChannelData(0)
      for (let i = 0; i < v.length; i++)
        v[i] = Math.sin((Math.PI * i) / v.length) * (Math.random() - 0.5) * 0.047
      const src = ac.createBufferSource(),
        f = ac.createBiquadFilter()
      f.type = 'bandpass'
      f.frequency.value = 580
      f.Q.value = 1.8
      src.buffer = b
      src.connect(f)
      f.connect(ac.destination)
      src.start()
      src.onended = () => {
        src.disconnect()
        f.disconnect()
      }
    }
  } catch {
    /* Unsupported audio leaves all controls active. */
  }
}
