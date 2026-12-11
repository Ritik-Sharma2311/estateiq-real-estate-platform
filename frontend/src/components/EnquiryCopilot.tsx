import { useMutation } from "@tanstack/react-query";
import { Copy, Sparkles } from "lucide-react";
import { useEffect } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, errorMessage } from "@/lib/api";
import type { Copilot, Enquiry } from "@/types";

const TONE = { hot: "bg-red-100 text-red-800", warm: "bg-amber-100 text-amber-800", cold: "bg-sky-100 text-sky-800" } as const;

export function EnquiryCopilotDialog({ enquiry, onClose }: { enquiry: Enquiry; onClose: () => void }) {
  const { mutate, data, isPending } = useMutation({ mutationFn: () => api<Copilot>(`/api/v1/enquiries/${enquiry.id}/copilot`, { method: "POST" }), onError: (e) => toast.error(errorMessage(e)) });
  useEffect(() => { mutate(); }, [mutate]);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Enquiry copilot</DialogTitle>
          <DialogDescription>{enquiry.contact_name} · {enquiry.property_title ?? "General enquiry"}</DialogDescription>
        </DialogHeader>
        {isPending && <p className="text-sm text-muted-foreground">Reading the enquiry…</p>}
        {data && (
          <div className="space-y-4 text-sm" data-testid="copilot-result">
            <div className="flex items-center gap-3">
              <span className={`rounded-full px-3 py-1 font-semibold capitalize ${TONE[data.lead.level]}`}>{data.lead.level} lead</span>
              <span className="text-muted-foreground">Score {data.lead.score}/100</span>
            </div>
            {data.lead.reasons.length > 0 && <ul className="list-disc space-y-0.5 pl-5 text-muted-foreground">{data.lead.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
            {data.summary && <div><p className="font-semibold">Summary</p><p>{data.summary}</p></div>}
            {data.suggested_reply ? (
              <div>
                <p className="font-semibold">Suggested reply</p>
                <p className="mt-1 whitespace-pre-wrap rounded-md bg-secondary p-3" data-testid="copilot-reply">{data.suggested_reply}</p>
                <div className="mt-2 flex items-center justify-between">
                  <Badge variant="outline">{data.source === "model" ? "Drafted by AI. Review before sending" : "Template draft. Review before sending"}</Badge>
                  <Button size="sm" variant="outline" onClick={() => { void navigator.clipboard.writeText(data.suggested_reply ?? ""); toast.success("Reply copied"); }}><Copy /> Copy</Button>
                </div>
              </div>
            ) : <p className="text-muted-foreground">The reply draft is unavailable right now. The lead score above is still valid.</p>}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

export function CopilotTrigger({ onClick }: { onClick: () => void }) {
  return <Button size="sm" variant="outline" onClick={onClick}><Sparkles /> AI assist</Button>;
}
