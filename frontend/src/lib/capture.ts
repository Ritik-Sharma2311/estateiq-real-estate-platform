/**
 * Microphone capture for the spoken call.
 *
 * It listens all the time and cuts the audio into sentences: a sentence starts when the voice rises above the
 * background noise and ends after a short pause. It keeps the last few hundred milliseconds from *before* the
 * voice rose, so the first word is never clipped. Because it never stops listening, the caller can interrupt
 * Maya in the middle of a reply ("barge in"): the page hears the voice start and stops her at once.
 */
export interface CaptureHandlers {
  /** The caller started talking (after a few frames of sustained voice, so a click or cough does not count). */
  onSpeechStart: () => void;
  /** A finished sentence as a 16 kHz mono WAV. */
  onUtterance: (wav: Blob, voicedMs: number) => void;
}

const FRAME = 4096;
const PREROLL_FRAMES = 6; // ~0.5 s kept from before the voice started
const MAX_UTTERANCE_MS = 20_000;
const MIN_VOICED_MS = 350;
const TARGET_RATE = 16_000;

export class VoiceCapture {
  private ctx: AudioContext;
  private source: MediaStreamAudioSourceNode;
  private node: ScriptProcessorNode;
  private sink: GainNode;
  private preroll: Float32Array[] = [];
  private frames: Float32Array[] = [];
  private noise = 0.004;
  private loud = 0;
  private voicedFrames = 0;
  private speaking = false;
  private lastVoice = 0;
  private startedAt = 0;
  private muted = false;
  /** Louder and longer voice is needed while Maya is talking, so her own sound leaking back is not an interruption. */
  private bargeIn = false;

  constructor(stream: MediaStream, private handlers: CaptureHandlers, private silenceMs = 800) {
    this.ctx = new AudioContext();
    void this.ctx.resume();
    this.source = this.ctx.createMediaStreamSource(stream);
    this.node = this.ctx.createScriptProcessor(FRAME, 1, 1);
    this.sink = this.ctx.createGain();
    this.sink.gain.value = 0; // the processor only runs while connected onwards; silence keeps it off the speakers
    this.source.connect(this.node);
    this.node.connect(this.sink);
    this.sink.connect(this.ctx.destination);
    this.node.onaudioprocess = (e) => this.process(e.inputBuffer.getChannelData(0));
  }

  setMuted(muted: boolean) {
    this.muted = muted;
    if (muted) this.reset();
  }

  /** True while Maya is speaking. */
  setBargeIn(on: boolean) {
    this.bargeIn = on;
  }

  /** Drop whatever is half-recorded (e.g. when the call ends). */
  reset() {
    this.speaking = false;
    this.loud = 0;
    this.voicedFrames = 0;
    this.frames = [];
  }

  stop() {
    this.node.onaudioprocess = null;
    this.source.disconnect();
    this.node.disconnect();
    this.sink.disconnect();
    void this.ctx.close();
  }

  private process(input: Float32Array) {
    if (this.muted) return;
    const frame = new Float32Array(input);
    let sum = 0;
    for (const v of frame) sum += v * v;
    const rms = Math.sqrt(sum / frame.length);
    const now = performance.now();
    const base = Math.min(0.08, Math.max(0.015, this.noise * 4));
    const threshold = this.bargeIn ? base * 2.5 : base;
    const needed = this.bargeIn ? 4 : 2; // frames of sustained voice before we call it speech (~85 ms each)
    const voiced = rms > threshold;

    if (!this.speaking) {
      this.noise = 0.97 * this.noise + 0.03 * rms; // learn the room's background level while nobody talks
      this.preroll.push(frame);
      if (this.preroll.length > PREROLL_FRAMES) this.preroll.shift();
      this.loud = voiced ? this.loud + 1 : 0;
      if (this.loud >= needed) {
        this.speaking = true;
        this.frames = [...this.preroll];
        this.voicedFrames = this.loud;
        this.lastVoice = now;
        this.startedAt = now;
        this.handlers.onSpeechStart();
      }
      return;
    }

    this.frames.push(frame);
    if (voiced) {
      this.lastVoice = now;
      this.voicedFrames += 1;
    }
    if (now - this.lastVoice > this.silenceMs || now - this.startedAt > MAX_UTTERANCE_MS) this.finish();
  }

  private finish() {
    const frames = this.frames;
    const voicedMs = (this.voicedFrames * FRAME * 1000) / this.ctx.sampleRate;
    this.reset();
    this.preroll = [];
    if (voicedMs < MIN_VOICED_MS) return;
    this.handlers.onUtterance(toWav(frames, this.ctx.sampleRate), voicedMs);
  }
}

/** Joins the frames, brings them down to 16 kHz and wraps them as a 16-bit mono WAV file. */
export function toWav(frames: Float32Array[], sampleRate: number): Blob {
  const length = frames.reduce((n, f) => n + f.length, 0);
  const merged = new Float32Array(length);
  let offset = 0;
  for (const f of frames) { merged.set(f, offset); offset += f.length; }
  const ratio = sampleRate / TARGET_RATE;
  const outLength = Math.floor(length / ratio);
  const pcm = new Int16Array(outLength);
  for (let i = 0; i < outLength; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(length, Math.floor((i + 1) * ratio));
    let acc = 0;
    for (let j = start; j < end; j++) acc += merged[j];
    const v = Math.max(-1, Math.min(1, acc / Math.max(1, end - start)));
    pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
  }
  const buffer = new ArrayBuffer(44 + pcm.length * 2);
  const view = new DataView(buffer);
  const text = (pos: number, s: string) => { for (let i = 0; i < s.length; i++) view.setUint8(pos + i, s.charCodeAt(i)); };
  text(0, "RIFF"); view.setUint32(4, 36 + pcm.length * 2, true); text(8, "WAVE"); text(12, "fmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, TARGET_RATE, true); view.setUint32(28, TARGET_RATE * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  text(36, "data"); view.setUint32(40, pcm.length * 2, true);
  new Int16Array(buffer, 44).set(pcm);
  return new Blob([buffer], { type: "audio/wav" });
}
