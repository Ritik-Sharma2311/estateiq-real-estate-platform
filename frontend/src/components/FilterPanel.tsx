import { RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PROPERTY_TYPES, titleCase } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useLocalities } from "@/hooks/queries";

export interface Filters {
  q: string;
  listing_type: string;
  property_type: string[];
  bedrooms: string[];
  locality: string[];
  min_price: string;
  max_price: string;
  furnishing_status: string;
}

export const EMPTY_FILTERS: Filters = { q: "", listing_type: "", property_type: [], bedrooms: [], locality: [], min_price: "", max_price: "", furnishing_status: "" };

export function filtersFromParams(p: URLSearchParams): Filters {
  return {
    q: p.get("q") ?? "",
    listing_type: p.get("listing_type") ?? "",
    property_type: p.getAll("property_type"),
    bedrooms: p.getAll("bedrooms"),
    locality: p.getAll("locality"),
    min_price: p.get("min_price") ?? "",
    max_price: p.get("max_price") ?? "",
    furnishing_status: p.get("furnishing_status") ?? "",
  };
}

function Chip({ active, children, onClick }: { active: boolean; children: React.ReactNode; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn("rounded-full border px-3 py-1 text-xs font-medium transition-colors", active ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-secondary")}
    >
      {children}
    </button>
  );
}

function toggle(list: string[], value: string) {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}

export function FilterPanel({ value, onChange, onReset }: { value: Filters; onChange: (patch: Partial<Filters>) => void; onReset: () => void }) {
  const { data: localities } = useLocalities();
  const [min, setMin] = useState(value.min_price);
  const [max, setMax] = useState(value.max_price);
  const [synced, setSynced] = useState({ min: value.min_price, max: value.max_price });
  if (synced.min !== value.min_price || synced.max !== value.max_price) {
    // Props changed (e.g. filters reset): adopt the new values during render.
    setSynced({ min: value.min_price, max: value.max_price });
    setMin(value.min_price);
    setMax(value.max_price);
  }
  const commitPrice = () => {
    if (min !== value.min_price || max !== value.max_price) onChange({ min_price: min, max_price: max });
  };
  const rent = value.listing_type === "RENT";
  // Keywords are sent after a short pause, not on every keystroke.
  const [q, setQ] = useState(value.q);
  const [qSeen, setQSeen] = useState(value.q);
  if (qSeen !== value.q) {
    setQSeen(value.q);
    setQ(value.q);
  }
  useEffect(() => {
    if (q.trim() === value.q) return;
    const t = setTimeout(() => onChange({ q: q.trim() }), 400);
    return () => clearTimeout(t);
  }, [q, value.q, onChange]);
  const presets = rent
    ? [["Under ₹15k", "", "15000"], ["₹15–30k", "15000", "30000"], ["₹30–60k", "30000", "60000"], ["₹60k+", "60000", ""]]
    : [["Under ₹50L", "", "5000000"], ["₹50L–1Cr", "5000000", "10000000"], ["₹1–2Cr", "10000000", "20000000"], ["₹2Cr+", "20000000", ""]];

  return (
    <form
      className="space-y-6"
      aria-label="Property filters"
      onSubmit={(e) => {
        e.preventDefault();
        commitPrice();
      }}
    >
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Filters</h2>
        <Button type="button" variant="ghost" size="sm" onClick={onReset}>
          <RotateCcw /> Reset
        </Button>
      </div>

      <fieldset className="space-y-2">
        <legend className="mb-2 text-sm font-medium">Looking to</legend>
        <div className="grid grid-cols-3 gap-1.5 rounded-lg bg-secondary p-1">
          {[["", "Any"], ["SALE", "Buy"], ["RENT", "Rent"]].map(([v, label]) => (
            <button key={v} type="button" onClick={() => onChange({ listing_type: v })} aria-pressed={value.listing_type === v} className={cn("rounded-md py-1.5 text-sm font-medium", value.listing_type === v ? "bg-card shadow" : "text-muted-foreground")}>
              {label}
            </button>
          ))}
        </div>
      </fieldset>

      <div className="space-y-2">
        <Label htmlFor="filter-q">Keywords</Label>
        <Input id="filter-q" value={q} placeholder="e.g. balcony, metro" onChange={(e) => setQ(e.target.value)} />
      </div>

      <fieldset className="space-y-2">
        <legend className="mb-2 text-sm font-medium">Location</legend>
        <div className="flex flex-wrap gap-1.5">
          {localities?.map((l) => (
            <Chip key={l.id} active={value.locality.includes(l.slug)} onClick={() => onChange({ locality: toggle(value.locality, l.slug) })}>
              {l.name}
            </Chip>
          ))}
        </div>
        {value.locality.length === 0 && <p className="text-xs text-muted-foreground">All of Delhi NCR</p>}
      </fieldset>

      <fieldset className="space-y-2">
        <legend className="mb-2 text-sm font-medium">Bedrooms (BHK)</legend>
        <div className="flex flex-wrap gap-1.5">
          {["1", "2", "3", "4", "5"].map((b) => (
            <Chip key={b} active={value.bedrooms.includes(b)} onClick={() => onChange({ bedrooms: toggle(value.bedrooms, b) })}>
              {b === "5" ? "5+" : b}
            </Chip>
          ))}
        </div>
      </fieldset>

      <fieldset className="space-y-2">
        <legend className="mb-2 text-sm font-medium">Property type</legend>
        <div className="flex flex-wrap gap-1.5">
          {PROPERTY_TYPES.map((t) => (
            <Chip key={t} active={value.property_type.includes(t)} onClick={() => onChange({ property_type: toggle(value.property_type, t) })}>
              {titleCase(t)}
            </Chip>
          ))}
        </div>
      </fieldset>

      <fieldset className="space-y-2">
        <legend className="mb-2 text-sm font-medium">Budget (₹{rent ? " per month" : ""})</legend>
        <div className="grid grid-cols-2 gap-2">
          <Input aria-label="Minimum price" inputMode="numeric" placeholder="Min" value={min} onChange={(e) => setMin(e.target.value.replace(/\D/g, ""))} onBlur={commitPrice} />
          <Input aria-label="Maximum price" inputMode="numeric" placeholder="Max" value={max} onChange={(e) => setMax(e.target.value.replace(/\D/g, ""))} onBlur={commitPrice} />
        </div>
        <div className="flex flex-wrap gap-1.5 pt-1">
          {presets.map(([label, lo, hi]) => (
            <Chip key={label} active={value.min_price === lo && value.max_price === hi} onClick={() => onChange(value.min_price === lo && value.max_price === hi ? { min_price: "", max_price: "" } : { min_price: lo, max_price: hi })}>
              {label}
            </Chip>
          ))}
        </div>
        {min && max && Number(min) > Number(max) && <p role="alert" className="text-xs text-destructive">Minimum is higher than maximum.</p>}
      </fieldset>

      <div className="space-y-2">
        <Label htmlFor="filter-furnishing">Furnishing</Label>
        <Select id="filter-furnishing" value={value.furnishing_status} onChange={(e) => onChange({ furnishing_status: e.target.value })}>
          <option value="">Any</option>
          <option value="UNFURNISHED">Unfurnished</option>
          <option value="SEMI_FURNISHED">Semi-furnished</option>
          <option value="FURNISHED">Furnished</option>
        </Select>
      </div>
    </form>
  );
}
