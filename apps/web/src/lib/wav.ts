export const MAX_RECORDING_SECONDS = 40
const SAMPLE_RATE = 16_000

// Web Audio downmixes the input to one channel. The worklet never writes to
// the output, so connecting it to the destination cannot play back the mic.
const processorSource = `
  class VoiceCapture extends AudioWorkletProcessor {
    process(inputs) {
      const mono = inputs[0][0];
      if (mono) this.port.postMessage(mono);
      return true;
    }
  }
  registerProcessor("voice-capture", VoiceCapture);
`

export function canRecordVoice() {
  return (
    typeof window !== 'undefined' &&
    typeof navigator.mediaDevices?.getUserMedia === 'function' &&
    typeof AudioContext === 'function' &&
    typeof AudioWorkletNode === 'function' &&
    typeof OfflineAudioContext === 'function'
  )
}

function encodeWav(samples: Float32Array): Blob {
  const bytes = samples.length * 2
  const data = new DataView(new ArrayBuffer(44 + bytes))
  function tag(offset: number, value: string) {
    for (let i = 0; i < value.length; i++) data.setUint8(offset + i, value.charCodeAt(i))
  }
  tag(0, 'RIFF')
  data.setUint32(4, 36 + bytes, true)
  tag(8, 'WAVE')
  tag(12, 'fmt ')
  data.setUint32(16, 16, true)
  data.setUint16(20, 1, true) // Linear PCM
  data.setUint16(22, 1, true)
  data.setUint32(24, SAMPLE_RATE, true)
  data.setUint32(28, SAMPLE_RATE * 2, true)
  data.setUint16(32, 2, true)
  data.setUint16(34, 16, true)
  tag(36, 'data')
  data.setUint32(40, bytes, true)
  for (let i = 0; i < samples.length; i++) {
    const sample = Math.max(-1, Math.min(1, samples[i]))
    data.setInt16(44 + i * 2, Math.round(sample * (sample < 0 ? 32768 : 32767)), true)
  }
  return new Blob([data], { type: 'audio/wav' })
}

/** One capture per explicit start. Disposing also handles a late permission grant. */
export class VoiceRecording {
  private context?: AudioContext
  private stream?: MediaStream
  private node?: AudioWorkletNode
  private timer?: number
  private closed = false
  private frames = 0
  private chunks: Float32Array[] = []

  async start(onLimit: () => void, onInterrupt: () => void) {
    const context = new AudioContext()
    this.context = context
    const url = URL.createObjectURL(new Blob([processorSource], { type: 'text/javascript' }))
    try {
      await Promise.all([context.resume(), context.audioWorklet.addModule(url)])
    } finally {
      URL.revokeObjectURL(url)
    }
    if (this.closed) return
    const stream = await navigator.mediaDevices.getUserMedia({
      video: false,
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    })
    if (this.closed) {
      stream.getTracks().forEach((track) => track.stop())
      return
    }
    this.stream = stream
    stream.getAudioTracks().forEach((track) => {
      track.onended = onInterrupt
    })
    const node = new AudioWorkletNode(context, 'voice-capture', {
      channelCountMode: 'explicit',
      channelCount: 1,
      outputChannelCount: [1],
    })
    this.node = node
    const maxFrames = context.sampleRate * MAX_RECORDING_SECONDS
    node.onprocessorerror = onInterrupt
    node.port.onmessage = ({ data }: MessageEvent<Float32Array>) => {
      if (this.closed) return
      const chunk = data.subarray(0, maxFrames - this.frames)
      this.chunks.push(chunk)
      this.frames += chunk.length
      if (this.frames >= maxFrames) onLimit()
    }
    context.createMediaStreamSource(stream).connect(node).connect(context.destination)
    this.timer = window.setTimeout(onLimit, MAX_RECORDING_SECONDS * 1000)
  }

  dispose() {
    if (this.closed) return
    this.closed = true
    window.clearTimeout(this.timer)
    this.stream?.getTracks().forEach((track) => {
      track.onended = null
      track.stop()
    })
    if (this.node) {
      this.node.onprocessorerror = null
      this.node.port.onmessage = null
      this.node.port.close()
      this.node.disconnect()
    }
    void this.context?.close().catch(() => {})
    this.chunks = []
  }

  async finish(): Promise<Blob | null> {
    const rate = this.context?.sampleRate
    const chunks = this.chunks
    this.dispose() // Release the device before resampling or recognizing.
    if (!rate || !chunks.length || this.frames < rate) return null
    const length = Math.floor((this.frames * SAMPLE_RATE) / rate)
    const renderer = new OfflineAudioContext(1, length, SAMPLE_RATE)
    const input = renderer.createBuffer(1, this.frames, rate)
    const channel = input.getChannelData(0)
    let offset = 0
    for (const chunk of chunks) {
      channel.set(chunk, offset)
      offset += chunk.length
    }
    const source = renderer.createBufferSource()
    source.buffer = input
    source.connect(renderer.destination)
    source.start()
    const rendered = await renderer.startRendering()
    return encodeWav(rendered.getChannelData(0))
  }
}
