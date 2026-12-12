import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { VoiceCapture } from "@/lib/capture";
import type { MayaChannels, MayaListing, MayaTurn, MayaVoiceTurn } from "@/types";

export interface Message { role: "customer" | "maya"; text: string; results?: MayaListing[]; meta?: string }
export type CallState = "off" | "listening" | "thinking" | "speaking";

const IDLE_HANGUP_MS = 60_000; // nobody has said anything for a minute: hang up instead of listening forever

type SpeechRecognitionCtor = new () => {
  lang: string; interimResults: boolean; maxAlternatives: number; onresult: ((e: { results: { 0: { 0: { transcript: string } } } }) => void) | null;
  onerror: ((e: { error: string }) => void) | null; onend: (() => void) | null; start(): void; stop(): void; abort(): void;
};

function browserRecognition(): SpeechRecognitionCtor | null {
  const w = window as unknown as { SpeechRecognition?: SpeechRecognitionCtor; webkitSpeechRecognition?: SpeechRecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

function meta(t: MayaTurn, extra: string[] = []): string {
  const parts = [...extra];
  if (t.matches !== null) parts.push(`${t.matches} open ${t.matches === 1 ? "flat matches" : "flats match"}`);
  if (t.search_ms !== null) parts.push(`search ${t.search_ms} ms`);
  parts.push(`${t.source === "model" ? "AI model" : "rules"} · ${t.took_ms} ms`);
  return parts.join(" · ");
}

/**
 * Everything the chat panel needs: text chat, plus a hands-free spoken "call".
 *
 * The call is event driven. The microphone is always being cut into sentences (see capture.ts), so:
 *  - a finished sentence is sent to the server and the answer is played;
 *  - if the caller starts talking while Maya is speaking, her audio stops at once (barge-in) and the new sentence is handled;
 *  - if the caller talks again while an answer is still being prepared, that older answer is shown but not spoken.
 */
export function useMaya(channels: MayaChannels | undefined) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [callState, setCallState] = useState<CallState>("off");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [handoff, setHandoff] = useState(false);
  const [muted, setMuted] = useState(false);
  const callId = useRef<string | null>(null);
  const active = useRef(false);
  const stream = useRef<MediaStream | null>(null);
  const capture = useRef<VoiceCapture | null>(null);
  const player = useRef<{ audio: HTMLAudioElement; done: () => void } | null>(null);
  const recognition = useRef<InstanceType<SpeechRecognitionCtor> | null>(null);
  const speaking = useRef(false);
  const lastSpeechAt = useRef(0); // when the caller last started talking
  const idleTimer = useRef<number | null>(null);
  const emptyHeard = useRef(0);

  const add = useCallback((m: Message) => setMessages((all) => [...all, m]), []);
  const markLastInterrupted = useCallback(() => setMessages((all) => {
    const i = all.map((m) => m.role).lastIndexOf("maya");
    return i < 0 ? all : all.map((m, k) => (k === i ? { ...m, meta: `${m.meta ?? ""} · interrupted`.replace(/^ · /, "") } : m));
  }), []);

  const absorb = useCallback((t: MayaTurn, extra: string[] = []) => {
    callId.current = t.call_id;
    if (t.handoff) setHandoff(true);
    add({ role: "maya", text: t.reply, results: t.results, meta: meta(t, [...extra, ...(t.lead_saved ? ["lead saved"] : [])]) });
  }, [add]);

  // ---- speaking: both voices can be stopped from one place ----
  const stopSpeaking = useCallback(() => {
    if (player.current) { player.current.audio.pause(); player.current.done(); player.current = null; }
    window.speechSynthesis?.cancel();
  }, []);

  const playReply = useCallback((b64: string, mime: string) => new Promise<void>((resolve) => {
    const audio = new Audio(`data:${mime};base64,${b64}`);
    const done = () => { if (player.current?.audio === audio) player.current = null; resolve(); };
    player.current = { audio, done };
    audio.onended = done;
    audio.onerror = done;
    audio.play().catch(done);
  }), []);

  const speakWithBrowser = useCallback((text: string) => new Promise<void>((resolve) => {
    if (!("speechSynthesis" in window)) return resolve();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "en-IN";
    u.onend = () => resolve();
    u.onerror = () => resolve();
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(u);
  }), []);

  /** Say it out loud, listening for an interruption the whole time. Returns false if the caller cut in. */
  const speak = useCallback(async (turn: { reply: string; audio_base64?: string | null; audio_mime?: string | null }) => {
    speaking.current = true;
    capture.current?.setBargeIn(true);
    setCallState("speaking");
    if (turn.audio_base64 && turn.audio_mime) await playReply(turn.audio_base64, turn.audio_mime);
    else await speakWithBrowser(turn.reply);
    const wasCut = !speaking.current; // barge-in clears the flag
    speaking.current = false;
    capture.current?.setBargeIn(false);
    return !wasCut;
  }, [playReply, speakWithBrowser]);

  const armIdleTimer = useCallback((hangUp: () => void) => {
    if (idleTimer.current) window.clearTimeout(idleTimer.current);
    idleTimer.current = window.setTimeout(hangUp, IDLE_HANGUP_MS);
  }, []);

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

  const endCall = useCallback((notice?: string) => {
    active.current = false;
    speaking.current = false;
    if (idleTimer.current) window.clearTimeout(idleTimer.current);
    stopSpeaking();
    recognition.current?.abort();
    capture.current?.stop();
    capture.current = null;
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    setCallState("off");
    setMuted(false);
    if (notice) setError(notice);
    if (callId.current) void api(`/api/v1/agent/calls/${callId.current}/end`, { method: "POST", auth: false }).catch(() => undefined);
    callId.current = null;
  }, [stopSpeaking]);

  // ---- one finished sentence from the microphone (Deepgram mode) ----
  const handleUtterance = useCallback(async (wav: Blob) => {
    if (!active.current) return;
    const sentAt = performance.now();
    setCallState("thinking");
    try {
      const turn = await api<MayaVoiceTurn>("/api/v1/agent/voice-turn", { method: "POST", auth: false, raw: wav, params: { call_id: callId.current } });
      if (!active.current) return;
      if (!turn.transcript) {
        emptyHeard.current += 1;
        if (emptyHeard.current >= 2) setError("I can't make out what you said. Try speaking a little closer to the microphone.");
        setCallState("listening");
        return;
      }
      emptyHeard.current = 0;
      setError(null);
      add({ role: "customer", text: turn.transcript });
      absorb(turn, [`hearing ${turn.stt_ms} ms`, `voice ${turn.tts_ms} ms`]);
      if (lastSpeechAt.current > sentAt) { setCallState("listening"); return; } // they kept talking: answer shown, not spoken
      if (!(await speak(turn))) markLastInterrupted();
    } catch (e) {
      setError(errorMessage(e));
    }
    if (active.current) setCallState("listening");
  }, [absorb, add, markLastInterrupted, speak]);

  // ---- browser speech engine (no Deepgram key): recognise one sentence at a time ----
  const browserLoop = useCallback(async () => {
    const Ctor = browserRecognition();
    if (!Ctor) { setError("This browser can't listen. Try Chrome, or type your message."); endCall(); return; }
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
      if (turn && active.current && !(await speak(turn))) markLastInterrupted();
    }
  }, [endCall, markLastInterrupted, sendText, speak]);

  const startCall = useCallback(async () => {
    setError(null);
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    } catch {
      setError("Microphone access was blocked. Allow it in the address bar, or type your message instead.");
      return;
    }
    active.current = true;
    emptyHeard.current = 0;
    const hangUp = () => endCall("The call ended after a minute of silence. Press Connect a call to talk again.");
    armIdleTimer(hangUp);
    capture.current = new VoiceCapture(stream.current, {
      onSpeechStart: () => {
        lastSpeechAt.current = performance.now();
        armIdleTimer(hangUp);
        if (speaking.current) { speaking.current = false; stopSpeaking(); } // barge-in: stop talking, listen
      },
      onUtterance: (wav) => { armIdleTimer(hangUp); if (channels?.voice) void handleUtterance(wav); },
    });
    if (channels?.voice) setCallState("listening");
    else void browserLoop();
  }, [armIdleTimer, browserLoop, channels?.voice, endCall, handleUtterance, stopSpeaking]);

  const toggleMute = useCallback(() => {
    setMuted((m) => { capture.current?.setMuted(!m); stream.current?.getAudioTracks().forEach((t) => { t.enabled = m; }); return !m; });
  }, []);

  // Closing the tab hangs up, so no call is left open on the server.
  useEffect(() => {
    const bye = () => { if (active.current && callId.current) navigator.sendBeacon?.(`/api/v1/agent/calls/${callId.current}/end`); };
    window.addEventListener("pagehide", bye);
    return () => { window.removeEventListener("pagehide", bye); active.current = false; capture.current?.stop(); stream.current?.getTracks().forEach((t) => t.stop()); };
  }, []);

  return {
    messages, callState, busy, error, handoff, muted, sendText, startCall, endCall: () => endCall(), toggleMute,
    stopSpeaking: () => { speaking.current = false; stopSpeaking(); },
    voiceMode: channels?.voice ? "deepgram" : "browser",
  };
}
