import { useMutation } from "@tanstack/react-query";
import { Send } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, errorMessage } from "@/lib/api";
import type { AskAnswer } from "@/types";

const SUGGESTIONS = ["Is the price fair?", "What amenities are included?", "Is it furnished?", "Who is the agent?"];

interface Turn { question: string; answer?: AskAnswer; error?: string }

export function AskProperty({ propertyId }: { propertyId: string }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const ask = useMutation({
    mutationFn: (question: string) => api<AskAnswer>(`/api/v1/properties/${propertyId}/ask`, { method: "POST", body: { question } }),
    onSuccess: (answer, question) => setTurns((t) => t.map((x) => (x.question === question && !x.answer && !x.error ? { ...x, answer } : x))),
    onError: (error, question) => setTurns((t) => t.map((x) => (x.question === question && !x.answer && !x.error ? { ...x, error: errorMessage(error) } : x))),
  });

  function submit(question: string) {
    const q = question.trim();
    if (q.length < 3 || ask.isPending) return;
    setTurns((t) => [...t, { question: q }]);
    setText("");
    ask.mutate(q);
  }

  return (
    <section aria-labelledby="ask-h" className="rounded-lg border bg-card p-5" data-testid="ask-property">
      <h2 id="ask-h" className="text-2xl font-bold">Ask about this property</h2>
      <p className="mt-1 text-sm text-muted-foreground">Answers come only from this listing's details, with the source shown. If it is not in the listing, we say so.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {SUGGESTIONS.map((s) => <button key={s} type="button" onClick={() => submit(s)} className="rounded-full border px-3 py-1 text-sm hover:bg-secondary">{s}</button>)}
      </div>
      <ul className="mt-4 space-y-4" aria-live="polite">
        {turns.map((t, i) => (
          <li key={i} className="space-y-2">
            <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-primary px-3 py-2 text-sm text-primary-foreground">{t.question}</p>
            <div className="max-w-[92%] rounded-lg bg-secondary px-3 py-2 text-sm">
              {t.error ? <p className="text-destructive">{t.error}</p> : !t.answer ? <p className="text-muted-foreground">Looking through the listing…</p> : (
                <>
                  <p data-testid="ask-answer">{t.answer.answer}</p>
                  {t.answer.citations.length > 0 && (
                    <ul className="mt-2 space-y-1 border-t pt-2 text-xs text-muted-foreground">
                      {t.answer.citations.map((c) => <li key={c.n}><span className="font-semibold text-foreground">[{c.n}] {c.label}:</span> {c.text}</li>)}
                    </ul>
                  )}
                  <Badge variant="outline" className="mt-2">{t.answer.source === "model" ? "AI answer" : "From the listing text"}</Badge>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
      <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); submit(text); }}>
        <Input aria-label="Your question" placeholder="Ask anything about this home…" value={text} maxLength={300} onChange={(e) => setText(e.target.value)} />
        <Button type="submit" disabled={ask.isPending || text.trim().length < 3}><Send /> Ask</Button>
      </form>
    </section>
  );
}
