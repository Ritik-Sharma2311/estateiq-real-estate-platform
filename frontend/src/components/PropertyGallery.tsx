import { ChevronLeft, ChevronRight, Expand } from "lucide-react";
import { useState, type KeyboardEvent } from "react";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import type { PropertyImage } from "@/types";
import { photo } from "@/lib/photo";
import { FALLBACK_IMAGE } from "./PropertyCard";

export function PropertyGallery({ images, title }: { images: PropertyImage[]; title: string }) {
  const [index, setIndex] = useState(0);
  const [open, setOpen] = useState(false);
  const list = images.length ? images : [{ id: "fallback", url: FALLBACK_IMAGE, alt_text: title, position: 0, is_primary: true }];
  const current = list[Math.min(index, list.length - 1)];
  const go = (delta: number) => setIndex((i) => (i + delta + list.length) % list.length);
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "ArrowRight") go(1);
    if (e.key === "ArrowLeft") go(-1);
  };

  return (
    <section aria-label="Property photos" onKeyDown={onKey}>
      <div className="relative overflow-hidden rounded-xl bg-muted">
        <img {...photo(current.url, "(min-width: 1024px) 840px, 100vw")} alt={current.alt_text || title} fetchPriority="high" className="aspect-[16/10] w-full object-cover" />
        {list.length > 1 && (
          <>
            <button type="button" onClick={() => go(-1)} aria-label="Previous photo" className="absolute left-3 top-1/2 grid size-10 -translate-y-1/2 place-items-center rounded-full bg-white/90 shadow hover:bg-white">
              <ChevronLeft className="size-5" />
            </button>
            <button type="button" onClick={() => go(1)} aria-label="Next photo" className="absolute right-3 top-1/2 grid size-10 -translate-y-1/2 place-items-center rounded-full bg-white/90 shadow hover:bg-white">
              <ChevronRight className="size-5" />
            </button>
          </>
        )}
        <button type="button" onClick={() => setOpen(true)} aria-label="Open fullscreen gallery" className="absolute bottom-3 right-3 flex items-center gap-1.5 rounded-full bg-white/90 px-3 py-1.5 text-xs font-medium shadow hover:bg-white">
          <Expand className="size-3.5" /> {index + 1} / {list.length}
        </button>
      </div>
      {list.length > 1 && (
        <ul className="mt-3 flex gap-2 overflow-x-auto pb-1">
          {list.map((img, i) => (
            <li key={img.id}>
              <button type="button" onClick={() => setIndex(i)} aria-label={`Show photo ${i + 1}`} aria-current={i === index} className={cn("overflow-hidden rounded-lg border-2", i === index ? "border-primary" : "border-transparent opacity-70 hover:opacity-100")}>
                <img {...photo(img.url, "96px")} alt="" loading="lazy" className="h-16 w-24 object-cover" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-4xl p-3" onKeyDown={onKey}>
          <DialogTitle className="sr-only">{title} – photo {index + 1}</DialogTitle>
          <DialogDescription className="sr-only">Use the arrow keys to move between photos.</DialogDescription>
          <img src={current.url} alt={current.alt_text || title} className="max-h-[80vh] w-full rounded-lg object-contain" />
        </DialogContent>
      </Dialog>
    </section>
  );
}
