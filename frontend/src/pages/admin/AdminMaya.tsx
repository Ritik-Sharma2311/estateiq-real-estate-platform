import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, CheckCircle2, Headphones, MessageSquareWarning, PhoneCall, Users } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { MayaCall, MayaCallDetail, MayaGap, MayaOverview } from "@/types";

type Tab = "calls" | "queue" | "gaps";

function Stat({ icon: Icon, label, value, testid }: { icon: typeof Bot; label: string; value: number | string; testid: string }) {
  return (
    <div className="rounded-xl border bg-card p-4 shadow-card" data-testid={testid}>
      <Icon className="size-5 text-accent" />
      <p className="mt-2 text-2xl font-bold">{value}</p>
      <p className="text-xs text-muted-foreground">{label}</p>
    </div>
  );
}

function Transcript({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, isLoading, error } = useQuery({ queryKey: ["maya-call", id], queryFn: () => api<MayaCallDetail>(`/api/v1/agent/admin/calls/${id}`) });
  return (
    <div className="rounded-xl border bg-card p-4 shadow-card" data-testid="maya-transcript">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-semibold">Transcript</h2>
        <Button variant="ghost" size="sm" onClick={onClose}>Close</Button>
      </div>
      {isLoading ? <ListSkeleton rows={3} /> : error || !data ? <ErrorState error={error} /> : (
        <>
          <p className="mb-3 text-xs text-muted-foreground">{data.channel === "VOICE" ? "Voice call" : "Chat"} · {data.turns} turns · {data.caller_name ?? "Unknown caller"}{data.caller_phone ? ` · ${data.caller_phone}` : ""}</p>
          <ul className="space-y-2">
            {data.transcript.map((m, i) => (
              <li key={i} className={cn("flex", m.role === "customer" ? "justify-end" : "justify-start")}>
                <div className={cn("max-w-[85%] rounded-xl px-3 py-2 text-sm", m.role === "customer" ? "bg-primary text-primary-foreground" : "bg-secondary")}>
                  {m.text}
                  {m.role === "maya" && (m.ms !== undefined || m.tools?.length) && <p className="mt-1 text-[11px] opacity-70">{m.tools?.length ? `${m.tools.join(", ")} · ` : ""}{m.ms} ms</p>}
                </div>
              </li>
            ))}
          </ul>
          {data.gaps.length > 0 && (
            <div className="mt-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-900">
              <p className="font-semibold">Could not answer</p>
              {data.gaps.map((g) => <p key={g.id}>“{g.question}” ({g.reason.replace("_", " ")})</p>)}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function CallsTable({ queue, onOpen }: { queue: boolean; onOpen: (id: string) => void }) {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["maya-calls", queue], queryFn: () => api<MayaCall[]>("/api/v1/agent/admin/calls", { params: { queue } }), refetchInterval: 10_000 });
  const resolve = useMutation({
    mutationFn: (id: string) => api(`/api/v1/agent/admin/calls/${id}/resolve`, { method: "POST" }),
    onSuccess: () => { toast.success("Marked as followed up"); void qc.invalidateQueries({ queryKey: ["maya-calls"] }); void qc.invalidateQueries({ queryKey: ["maya-overview"] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (isLoading) return <ListSkeleton rows={4} />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (!data?.length) return <EmptyState title={queue ? "Nobody is waiting for a person" : "No calls yet"} description={queue ? "When Maya hands a customer over, they appear here." : "Open the assistant on the site and say hello."} />;
  return (
    <div className="relative overflow-x-auto rounded-xl border bg-card shadow-card">
      <table className="w-full min-w-[720px] text-sm"><caption className="sr-only">Calls</caption>
        <thead className="bg-secondary/60 text-left text-xs uppercase text-muted-foreground"><tr><th className="p-3">Caller</th><th className="p-3">Channel</th><th className="p-3">Last message</th><th className="p-3">Started</th><th className="p-3">Outcome</th><th className="p-3"><span className="sr-only">Actions</span></th></tr></thead>
        <tbody>
          {data.map((c) => (
            <tr key={c.id} className="border-t align-top" data-testid="maya-call-row">
              <td className="p-3"><p className="font-medium">{c.caller_name ?? "Unknown"}</p><p className="text-xs text-muted-foreground">{c.caller_phone ?? "no number yet"}</p></td>
              <td className="p-3"><Badge variant={c.channel === "VOICE" ? "info" : "default"}>{c.channel === "VOICE" ? "Voice" : "Chat"}</Badge></td>
              <td className="max-w-xs p-3"><p className="line-clamp-2 text-xs text-muted-foreground">{c.last_message}</p></td>
              <td className="p-3 text-muted-foreground">{formatDate(c.started_at, true)}</td>
              <td className="space-y-1 p-3">
                {c.lead_enquiry_id && <Badge variant="success">Lead</Badge>}{" "}
                {c.handoff && <Badge variant={c.handoff_resolved ? "default" : "warning"}>{c.handoff_resolved ? "Handled" : "Needs a person"}</Badge>}
                {c.handoff_reason && !c.handoff_resolved && <p className="text-[11px] text-muted-foreground">{c.handoff_reason}</p>}
              </td>
              <td className="space-x-1 p-3 text-right">
                <Button size="sm" variant="outline" onClick={() => onOpen(c.id)}>Transcript</Button>
                {c.handoff && !c.handoff_resolved && <Button size="sm" onClick={() => resolve.mutate(c.id)} disabled={resolve.isPending}>Done</Button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Gaps() {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["maya-gaps"], queryFn: () => api<MayaGap[]>("/api/v1/agent/admin/gaps"), refetchInterval: 10_000 });
  const resolve = useMutation({
    mutationFn: (id: string) => api(`/api/v1/agent/admin/gaps/${id}/resolve`, { method: "POST" }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["maya-gaps"] }); void qc.invalidateQueries({ queryKey: ["maya-overview"] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (isLoading) return <ListSkeleton rows={4} />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (!data?.length) return <EmptyState title="No open knowledge gaps" description="Questions Maya couldn't answer from the listings show up here." />;
  const label: Record<string, string> = { no_results: "No matching listing", not_in_listing: "Not in the listing", unclear: "Not understood" };
  return (
    <ul className="space-y-2">
      {data.map((g) => (
        <li key={g.id} className="flex items-center justify-between gap-3 rounded-xl border bg-card p-3 shadow-card" data-testid="maya-gap">
          <div><p className="text-sm font-medium">“{g.question}”</p><p className="text-xs text-muted-foreground">{label[g.reason] ?? g.reason} · {formatDate(g.created_at, true)}</p></div>
          <Button size="sm" variant="outline" onClick={() => resolve.mutate(g.id)}><CheckCircle2 /> Resolved</Button>
        </li>
      ))}
    </ul>
  );
}

export function AdminMaya() {
  const [tab, setTab] = useState<Tab>("calls");
  const [open, setOpen] = useState<string | null>(null);
  const { data: o } = useQuery({ queryKey: ["maya-overview"], queryFn: () => api<MayaOverview>("/api/v1/agent/admin/overview"), refetchInterval: 10_000 });
  const tabs: { id: Tab; label: string }[] = [{ id: "calls", label: "Call log" }, { id: "queue", label: `Human queue${o?.human_queue ? ` (${o.human_queue})` : ""}` }, { id: "gaps", label: `Knowledge gaps${o?.open_gaps ? ` (${o.open_gaps})` : ""}` }];
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Maya, the AI sales assistant</h1>
        <p className="text-sm text-muted-foreground">Every call and chat, the customers waiting for a person, and the questions she could not answer.</p>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat icon={PhoneCall} label="Conversations" value={o?.calls ?? "–"} testid="maya-stat-calls" />
        <Stat icon={Headphones} label="Voice calls" value={o?.voice_calls ?? "–"} testid="maya-stat-voice" />
        <Stat icon={Users} label="Leads captured" value={o?.leads ?? "–"} testid="maya-stat-leads" />
        <Stat icon={Bot} label="Waiting for a person" value={o?.human_queue ?? "–"} testid="maya-stat-queue" />
        <Stat icon={MessageSquareWarning} label="Open knowledge gaps" value={o?.open_gaps ?? "–"} testid="maya-stat-gaps" />
      </div>
      <div role="tablist" className="flex gap-1 border-b">
        {tabs.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => { setTab(t.id); setOpen(null); }} data-testid={`maya-tab-${t.id}`}
            className={cn("border-b-2 px-4 py-2 text-sm font-medium", tab === t.id ? "border-accent text-primary" : "border-transparent text-muted-foreground hover:text-foreground")}>{t.label}</button>
        ))}
      </div>
      <div className={cn("grid gap-4", open && tab !== "gaps" && "lg:grid-cols-[1fr_380px]")}>
        <div className="min-w-0">{tab === "gaps" ? <Gaps /> : <CallsTable queue={tab === "queue"} onOpen={setOpen} />}</div>
        {open && tab !== "gaps" && <Transcript id={open} onClose={() => setOpen(null)} />}
      </div>
    </div>
  );
}
