import { useQuery } from "@tanstack/react-query";
import { Bot, Mic, MicOff, PhoneOff, Send, Square, UserRound, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useMaya, type CallState } from "@/lib/maya";
import { photo } from "@/lib/photo";
import { cn } from "@/lib/utils";
import type { MayaChannels, MayaListing } from "@/types";

const SUGGESTIONS = ["3 BHK apartment in Gurugram under 2 crore", "2 BHK for rent in Noida", "Villa with a pool", "Talk to a human"];
const STATE_LABEL: Record<CallState, string> = { off: "", listening: "Listening… speak now", thinking: "Thinking…", speaking: "Maya is speaking (talk to interrupt)" };

function ListingChip({ l }: { l: MayaListing }) {
  return (
    <Link to={`/properties/${l.id}`} className="flex gap-3 rounded-lg border bg-card p-2 hover:bg-secondary" data-testid="maya-listing">
      {l.image && <img alt="" className="size-14 shrink-0 rounded-md object-cover" loading="lazy" {...photo(l.image, "56px")} />}
      <span className="min-w-0 text-sm">
        <span className="block truncate font-medium">{l.title}</span>
        <span className="block text-xs text-muted-foreground">{l.locality} · {l.area_sqft} sq ft · {l.listing_type === "RENT" ? "for rent" : "for sale"}</span>
        <span className="block text-xs font-semibold">{l.price_spoken}</span>
      </span>
    </Link>
  );
}

export function Maya() {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const location = useLocation();
  const { data: channels } = useQuery({ queryKey: ["maya-channels"], queryFn: () => api<MayaChannels>("/api/v1/agent/channels", { auth: false }), staleTime: 300_000, enabled: open });
  const maya = useMaya(channels);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => { end.current?.scrollIntoView?.({ block: "end" }); }, [maya.messages, maya.callState]);
  useEffect(() => { const h = () => setOpen(true); window.addEventListener("open-maya", h); return () => window.removeEventListener("open-maya", h); }, []);
  if (location.pathname.startsWith("/admin")) return null;

  const calling = maya.callState !== "off";
  const submit = (value: string) => { if (value.trim() && !maya.busy) { void maya.sendText(value); setText(""); } };

  return (
    <>
      {!open && (
        <button
          type="button" onClick={() => setOpen(true)} data-testid="maya-open"
          className="fixed bottom-5 right-5 z-40 flex items-center gap-2 rounded-full bg-accent px-5 py-3 font-semibold text-accent-foreground shadow-lg hover:opacity-95"
        >
          <Bot className="size-5" /> Talk to Maya
        </button>
      )}
      {open && (
        <section aria-label="Maya, the EstateIQ assistant" data-testid="maya-panel"
          className="fixed inset-x-3 bottom-3 z-50 flex max-h-[80vh] flex-col overflow-hidden rounded-2xl border bg-background shadow-2xl sm:inset-x-auto sm:right-5 sm:bottom-5 sm:w-[390px]">
          <header className="flex items-center justify-between bg-primary px-4 py-3 text-primary-foreground">
            <div className="flex items-center gap-2">
              <span className={cn("grid size-9 place-items-center rounded-full bg-accent text-accent-foreground", calling && "animate-pulse")}><Bot className="size-5" /></span>
              <div>
                <p className="font-semibold leading-tight">Maya</p>
                <p className="text-xs opacity-80" data-testid="maya-state">{calling ? STATE_LABEL[maya.callState] : "EstateIQ sales assistant"}</p>
              </div>
            </div>
            <button type="button" aria-label="Close assistant" onClick={() => { maya.endCall(); setOpen(false); }} className="rounded p-1 hover:bg-white/10"><X className="size-5" /></button>
          </header>

          <div className="min-h-[220px] flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite" data-testid="maya-log">
            {maya.messages.length === 0 && (
              <div className="space-y-3">
                <p className="rounded-xl bg-secondary p-3 text-sm">Hi, I'm Maya. Tell me what home you're looking for. You can type, or press <b>Connect a call</b> and just talk. I only quote real listings, and if I don't know, I'll get a person to call you.</p>
                <div className="flex flex-wrap gap-2">
                  {SUGGESTIONS.map((s) => <button key={s} type="button" onClick={() => submit(s)} className="rounded-full border px-3 py-1 text-xs hover:bg-secondary">{s}</button>)}
                </div>
              </div>
            )}
            {maya.messages.map((m, i) => (
              <div key={i} className={cn("flex flex-col gap-1.5", m.role === "customer" ? "items-end" : "items-start")}>
                <p className={cn("max-w-[88%] rounded-2xl px-3 py-2 text-sm", m.role === "customer" ? "bg-primary text-primary-foreground" : "bg-secondary")} data-testid={`maya-msg-${m.role}`}>{m.text}</p>
                {m.results?.map((l) => <ListingChip key={l.id} l={l} />)}
                {m.meta && <p className="text-[11px] text-muted-foreground" data-testid="maya-meta">{m.meta}</p>}
              </div>
            ))}
            {maya.busy && <p className="text-xs text-muted-foreground">Maya is typing…</p>}
            {maya.handoff && <p className="flex items-center gap-2 rounded-lg bg-amber-50 p-2 text-xs text-amber-900"><UserRound className="size-4" /> A teammate has been asked to call you back.</p>}
            {maya.error && <p role="alert" className="rounded-lg bg-red-50 p-2 text-xs text-red-800">{maya.error}</p>}
            <div ref={end} />
          </div>

          <div className="space-y-2 border-t p-3">
            {calling ? (
              <div className="flex gap-2">
                <Button variant="destructive" className="flex-1" onClick={maya.endCall} data-testid="maya-end"><PhoneOff /> End call</Button>
                <Button variant="outline" aria-pressed={maya.muted} onClick={maya.toggleMute} data-testid="maya-mute">{maya.muted ? <MicOff /> : <Mic />} {maya.muted ? "Unmute" : "Mute"}</Button>
                {maya.callState === "speaking" && <Button variant="outline" onClick={maya.stopSpeaking} data-testid="maya-stop"><Square /> Stop</Button>}
              </div>
            ) : (
              <Button className="w-full" onClick={() => void maya.startCall()} data-testid="maya-call"><Mic /> Connect a call</Button>
            )}
            <form onSubmit={(e) => { e.preventDefault(); submit(text); }} className="flex gap-2">
              <input aria-label="Message Maya" value={text} onChange={(e) => setText(e.target.value)} placeholder="Or type here…" maxLength={600}
                className="h-10 min-w-0 flex-1 rounded-md border bg-background px-3 text-sm" data-testid="maya-input" />
              <Button type="submit" size="icon" aria-label="Send" disabled={maya.busy || !text.trim()}><Send /></Button>
            </form>
            <p className="text-center text-[11px] text-muted-foreground">
              {maya.voiceMode === "deepgram" ? "Voice: Deepgram speech recognition" : "Voice: your browser's speech engine (Chrome works best)"} · listings are demo data
            </p>
          </div>
        </section>
      )}
    </>
  );
}
