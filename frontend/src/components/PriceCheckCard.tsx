import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { formatPrice } from "@/lib/format";
import type { PriceCheck } from "@/types";

const VERDICT: Record<PriceCheck["verdict"], { label: string; tone: string }> = {
  below_market: { label: "Below market", tone: "bg-emerald-100 text-emerald-800" },
  fair: { label: "Fairly priced", tone: "bg-sky-100 text-sky-800" },
  above_market: { label: "Above market", tone: "bg-amber-100 text-amber-800" },
  well_above_market: { label: "Well above market", tone: "bg-red-100 text-red-800" },
  insufficient_data: { label: "Not enough data", tone: "bg-slate-100 text-slate-700" },
};

export function PriceCheckCard({ propertyId, listing }: { propertyId: string; listing: "SALE" | "RENT" }) {
  const { data, isLoading } = useQuery({ queryKey: ["price-check", propertyId], queryFn: () => api<PriceCheck>(`/api/v1/properties/${propertyId}/price-check`), staleTime: 5 * 60_000 });
  if (isLoading) return <Skeleton className="h-40 w-full" />;
  if (!data) return null;
  const v = VERDICT[data.verdict];
  const unit = listing === "RENT" ? "/sq ft/month" : "/sq ft";
  return (
    <section aria-labelledby="pc-h" className="rounded-lg border bg-card p-5" data-testid="price-check">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="pc-h" className="text-2xl font-bold">Is the price fair?</h2>
        <span className={`rounded-full px-3 py-1 text-sm font-semibold ${v.tone}`} data-testid="price-verdict">{v.label}{data.delta_percent !== null && data.verdict !== "fair" ? ` (${data.delta_percent > 0 ? "+" : ""}${data.delta_percent}%)` : ""}</span>
      </div>
      <p className="mt-2 text-sm">{data.explanation}</p>
      {data.market_median_per_sqft && (
        <dl className="mt-4 grid grid-cols-3 gap-3 text-sm">
          <div><dt className="text-muted-foreground">This listing</dt><dd className="font-semibold">₹{Math.round(Number(data.listing_price_per_sqft)).toLocaleString("en-IN")}{unit}</dd></div>
          <div><dt className="text-muted-foreground">Market median</dt><dd className="font-semibold">₹{Math.round(Number(data.market_median_per_sqft)).toLocaleString("en-IN")}{unit}</dd></div>
          <div><dt className="text-muted-foreground">Typical for this size</dt><dd className="font-semibold">{formatPrice(data.typical_price_low!, listing)} – {formatPrice(data.typical_price_high!, listing)}</dd></div>
        </dl>
      )}
      {data.comparables.length > 0 && (
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer font-medium">Compared with {data.comparables_count} similar listings {data.scope === "locality" ? "in this locality" : data.scope === "within_5km" ? "within 5 km" : "within 15 km"}</summary>
          <ul className="mt-2 divide-y rounded-md border">
            {data.comparables.map((c) => (
              <li key={c.id} className="flex items-center justify-between gap-3 p-2"><Link className="truncate hover:underline" to={`/properties/${c.id}`}>{c.title}</Link><span className="shrink-0 text-muted-foreground">{c.area_sqft} sq ft · ₹{Math.round(Number(c.price_per_sqft)).toLocaleString("en-IN")}{unit}</span></li>
            ))}
          </ul>
        </details>
      )}
      <Badge variant="outline" className="mt-3">{data.explanation_source === "model" ? "Explained by AI. Numbers calculated from listings" : "Calculated from similar listings"}</Badge>
    </section>
  );
}
