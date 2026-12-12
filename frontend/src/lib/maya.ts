import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { MayaChannels, MayaListing, MayaTurn, MayaVoiceTurn } from "@/types";

export interface Message { role: "customer" | "maya"; text: string; results?: MayaListing[]; meta?: string }
export type CallState = "off" | "listening" | "thinking" | "speaking";

const VOICE_LEVEL = 0.025; // how loud counts as speech (0-1)
const SILENCE_MS = 1100; // quiet this long after speaking = the sentence is over
const MAX_UTTERANCE_MS = 20_000;

type SpeechRecognitionCtor = new () => {
  lang: string; interimResults: boolean; maxAlternatives: number; onresult: ((e: { results: { 0: { 0: { transcript: string } } } }) => void) | null;
  onerror: ((e: { error: string }) => void) | null; onend: (() => void) | null; start(): void; stop(): void; abort(): void;
};

function browserRecognition(): SpeechRecognitionCtor | null {
  const w = window as unknown as { SpeechRecognition?: SpeechRecognitionCtor; webkitSpeechRecognition?: SpeechRecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

function pickMime(): string | undefined {
  return ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((m) => typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(m));
}

function meta(t: MayaTurn, extra: string[] = []): string {
  const parts = [...extra];
  if (t.matches !== null) parts.push(`${t.matches} open ${t.matches === 1 ? "flat matches" : "flats match"}`);
  if (t.search_ms !== null) parts.push(`search ${t.search_ms} ms`);
  parts.push(`${t.source === "model" ? "AI model" : "rules"} · ${t.took_ms} ms`);
  return parts.join(" · ");
}

/** Everything the chat panel needs: text chat, plus a hands-free spoken "call". */
export function useMaya(channels: MayaChannels | undefined) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [callState, setCallState] = useState<CallState>("off");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [handoff, setHandoff] = useState(false);
  const callId = useRef<string | null>(null);
  const active = useRef(false);
  const stream = useRef<MediaStream | null>(null);
  const audioCtx = useRef<AudioContext | null>(null);
  const player = useRef<HTMLAudioElement | null>(null);
  const recognition = useRef<InstanceType<SpeechRecognitionCtor> | null>(null);

  const add = useCallback((m: Message) => setMessages((all) => [...all, m]), []);

  const absorb = useCallback((t: MayaTurn, extra: string[] = []) => {
    callId.current = t.call_id;
    if (t.handoff) setHandoff(true);
    add({ role: "maya", text: t.reply, results: t.results, meta: meta(t, [...extra, ...(t.lead_saved ? ["lead saved"] : [])]) });
  }, [add]);

  const speakWithBrowser = useCallback((text: string) => new Promise<void>((resolve) => {
    if (!("speechSynthesis" in window)) return resolve();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "en-IN";
    u.onend = () => resolve();
    u.onerror = () => resolve();
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(u);
  }), []);

  const sendText = useCallback(async (text: string, channel: "CHAT" | "VOICE" = "CHAT"): Promise<MayaTurn | null> => {
    const clean = text.trim();
    if (!clean) return null;
    setError(null);
    add({ role: "customer", text: clean });
    setBusy(true);
    try {
      const turn = await api<MayaTurn>("/api/v1/agent/message", { method: "POST", auth: false, body: { text: clean, call_id: callId.current, channel } });
      absorb(turn);
      return turn;
    } catch (e) {
      setError(errorMessage(e));
      return null;
    } finally {
      setBusy(false);
    }
  }, [absorb, add]);

  // ---- recording one sentence (voice-activity detection: start when loud, stop after a pause) ----
  const recordUtterance = useCallback((): Promise<Blob | null> => new Promise((resolve) => {
    const s = stream.current;
    if (!s) return resolve(null);
    const ctx = (audioCtx.current ??= new AudioContext());
    void ctx.resume();
    const source = ctx.createMediaStreamSource(s);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    source.connect(analyser);
    const recorder = new MediaRecorder(s, { mimeType: pickMime() });
    const chunks: Blob[] = [];
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    const samples = new Float32Array(analyser.fftSize);
    const begin = performance.now();
    let spoke = false;
    let lastVoice = 0;
    let finished = false;
    const finish = (keep: boolean) => {
      if (finished) return;
      finished = true;
      clearInterval(timer);
      source.disconnect();
      recorder.onstop = () => resolve(keep && chunks.length ? new Blob(chunks, { type: recorder.mimeType }) : null);
      if (recorder.state !== "inactive") recorder.stop();
      else resolve(null);
    };
    const timer = window.setInterval(() => {
      if (!active.current) return finish(false);
      analyser.getFloatTimeDomainData(samples);
      let sum = 0;
      for (const v of samples) sum += v * v;
      const now = performance.now();
      if (Math.sqrt(sum / samples.length) > VOICE_LEVEL) { spoke = true; lastVoice = now; }
      if (spoke && now - lastVoice > SILENCE_MS) finish(true);
      else if (now - begin > MAX_UTTERANCE_MS) finish(spoke);
    }, 60);
    recorder.start(250);
  }), []);

  const playReply = useCallback((b64: string, mime: string) => new Promise<void>((resolve) => {
    const audio = new Audio(`data:${mime};base64,${b64}`);
    player.current = audio;
    audio.onended = () => resolve();
    audio.onerror = () => resolve();
    audio.play().catch(() => resolve());
  }), []);

  const listenLoopDeepgram = useCallback(async () => {
    while (active.current) {
      setCallState("listening");
      const clip = await recordUtterance();
      if (!active.current) break;
      if (!clip || clip.size < 800) continue;
      setCallState("thinking");
      try {
        const turn = await api<MayaVoiceTurn>("/api/v1/agent/voice-turn", { method: "POST", auth: false, raw: clip, params: { call_id: callId.current } });
        if (!turn.transcript) continue;
        add({ role: "customer", text: turn.transcript });
        absorb(turn, [`hearing ${turn.stt_ms} ms`, `voice ${turn.tts_ms} ms`]);
        if (!active.current) break;
        setCallState("speaking");
        if (turn.audio_base64 && turn.audio_mime) await playReply(turn.audio_base64, turn.audio_mime);
        else await speakWithBrowser(turn.reply);
      } catch (e) {
        setError(errorMessage(e));
        await new Promise((r) => setTimeout(r, 1500));
      }
    }
  }, [absorb, add, playReply, recordUtterance, speakWithBrowser]);

  const listenLoopBrowser = useCallback(async () => {
    const Ctor = browserRecognition();
    if (!Ctor) { setError("This browser can't listen. Try Chrome, or type your message."); active.current = false; setCallState("off"); return; }
    while (active.current) {
      setCallState("listening");
      const heard = await new Promise<string>((resolve) => {
        const rec = new Ctor();
        recognition.current = rec;
        rec.lang = "en-IN";
        rec.interimResults = false;
        rec.maxAlternatives = 1;
        let text = "";
        rec.onresult = (e) => { text = e.results[0][0].transcript; };
        rec.onerror = () => resolve("");
        rec.onend = () => resolve(text);
        rec.start();
      });
      if (!active.current) break;
      if (!heard) { await new Promise((r) => setTimeout(r, 400)); continue; }
      setCallState("thinking");
      const turn = await sendText(heard, "VOICE");
      if (turn && active.current) { setCallState("speaking"); await speakWithBrowser(turn.reply); }
    }
  }, [sendText, speakWithBrowser]);

  const startCall = useCallback(async () => {
    setError(null);
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      setError("Microphone access was blocked. Allow it in the address bar, or type your message instead.");
      return;
    }
    active.current = true;
    if (channels?.voice) void listenLoopDeepgram();
    else {
      stream.current.getTracks().forEach((t) => t.stop());
      stream.current = null;
      void listenLoopBrowser();
    }
  }, [channels?.voice, listenLoopBrowser, listenLoopDeepgram]);

  const endCall = useCallback(() => {
    active.current = false;
    player.current?.pause();
    recognition.current?.abort();
    window.speechSynthesis?.cancel();
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    setCallState("off");
    if (callId.current) void api(`/api/v1/agent/calls/${callId.current}/end`, { method: "POST", auth: false }).catch(() => undefined);
    callId.current = null;
  }, []);

  useEffect(() => () => { active.current = false; stream.current?.getTracks().forEach((t) => t.stop()); }, []);

  return { messages, callState, busy, error, handoff, sendText, startCall, endCall, voiceMode: channels?.voice ? "deepgram" : "browser" };
}
