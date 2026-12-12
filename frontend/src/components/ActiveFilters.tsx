import { X } from "lucide-react";
import type { Filters } from "@/components/FilterPanel";
import { titleCase } from "@/lib/format";
import { formatPrice } from "@/lib/format";

export interface Chip {
  key: string;
  label: string;
  patch: Partial<Filters>;
}

const FURNISHING: Record<string, string> = { UNFURNISHED: "Unfurnished", SEMI_FURNISHED: "Semi-furnished", FURNISHED: "Furnished" };

/** One removable chip per active condition. `placeName` maps a locality slug to its display name. */
export function chipsFor(f: Filters, placeName: (slug: string) => string, known: (slug: string) => boolean): Chip[] {
  const chips: Chip[] = [];
  if (f.q) chips.push({ key: "q", label: `“${f.q}”`, patch: { q: "" } });
  if (f.listing_type) chips.push({ key: "listing", label: f.listing_type === "SALE" ? "Buy" : "Rent", patch: { listing_type: "" } });
  f.locality.forEach((s) =>
    chips.push({ key: `loc-${s}`, label: known(s) ? placeName(s) : `${s.charAt(0).toUpperCase()}${s.slice(1)} (no listings)`, patch: { locality: f.locality.filter((x) => x !== s) } }),
  );
  f.bedrooms.forEach((b) => chips.push({ key: `bhk-${b}`, label: b === "5" ? "5+ BHK" : `${b} BHK`, patch: { bedrooms: f.bedrooms.filter((x) => x !== b) } }));
  f.property_type.forEach((t) => chips.push({ key: `type-${t}`, label: titleCase(t), patch: { property_type: f.property_type.filter((x) => x !== t) } }));
  const rent = f.listing_type === "RENT";
  const money = (v: string) => formatPrice(v, rent ? "RENT" : "SALE");
  if (f.min_price && f.max_price) chips.push({ key: "price", label: `${money(f.min_price)} – ${money(f.max_price)}`, patch: { min_price: "", max_price: "" } });
  else if (f.min_price) chips.push({ key: "min", label: `From ${money(f.min_price)}`, patch: { min_price: "" } });
  else if (f.max_price) chips.push({ key: "max", label: `Up to ${money(f.max_price)}`, patch: { max_price: "" } });
  if (f.furnishing_status) chips.push({ key: "furn", label: FURNISHING[f.furnishing_status] ?? f.furnishing_status, patch: { furnishing_status: "" } });
  return chips;
}

export function ActiveFilters({ chips, onRemove, onClear }: { chips: Chip[]; onRemove: (patch: Partial<Filters>) => void; onClear: () => void }) {
  if (chips.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Active filters" data-testid="active-filters">
      {chips.map((c) => (
        <button
          key={c.key}
          type="button"
          onClick={() => onRemove(c.patch)}
          data-testid="filter-chip"
          aria-label={`Remove filter ${c.label}`}
          className="group inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-primary/5 py-1 pl-3 pr-2 text-xs font-medium text-primary transition hover:border-accent/40 hover:bg-accent/10 hover:text-accent"
        >
          {c.label}
          <X className="size-3.5 rounded-full opacity-60 group-hover:opacity-100" aria-hidden="true" />
        </button>
      ))}
      <button type="button" onClick={onClear} data-testid="clear-all" className="px-1 text-xs font-medium text-muted-foreground underline-offset-4 hover:text-foreground hover:underline">
        Clear all
      </button>
    </div>
  );
}
