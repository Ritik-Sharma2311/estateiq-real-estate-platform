import { useQuery } from "@tanstack/react-query";
import { Trophy, X } from "lucide-react";
import { Link } from "react-router-dom";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/States";
import { Button } from "@/components/ui/button";
import { useDocumentTitle } from "@/hooks/queries";
import { api } from "@/lib/api";
import { bhkLabel, formatArea, formatPrice, pricePerSqft, titleCase } from "@/lib/format";
import { useCompare } from "@/stores/compare";
import type { PropertyDetail } from "@/types";
import { photo } from "@/lib/photo";

export default function Compare() {
  useDocumentTitle("Compare properties");
  const { ids, remove, clear } = useCompare();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["compare", ids],
    queryFn: () => api<PropertyDetail[]>("/api/v1/properties/compare", { params: { ids: ids.join(",") }, auth: false }),
    enabled: ids.length >= 2,
  });

  if (ids.length < 2)
    return (
      <div className="container py-16">
        <EmptyState title="Pick at least two homes to compare" description="Use the compare button on any listing. You can compare up to four properties side by side." action={<Button asChild><Link to="/properties">Browse homes</Link></Button>} />
      </div>
    );
  if (isLoading) return <div className="container py-10"><ListSkeleton rows={6} /></div>;
  if (error || !data) return <div className="container py-10"><ErrorState error={error} onRetry={() => refetch()} /></div>;

  const best = (fn: (p: PropertyDetail) => number, min = true) => {
    const vals = data.map(fn);
    return min ? Math.min(...vals) : Math.max(...vals);
  };
  const lowestPsf = best((p) => pricePerSqft(p.price, p.area_sqft));
  const largest = best((p) => p.area_sqft, false);
  const sameListing = new Set(data.map((p) => p.listing_type)).size === 1;
  const lowestPrice = best((p) => Number(p.price));

  const rows: [string, (p: PropertyDetail) => React.ReactNode, ((p: PropertyDetail) => boolean)?][] = [
    ["Price", (p) => <b>{formatPrice(p.price, p.listing_type)}</b>, (p) => sameListing && Number(p.price) === lowestPrice],
    ["Listing", (p) => (p.listing_type === "SALE" ? "For sale" : "For rent")],
    ["Locality", (p) => p.locality.name],
    ["Type", (p) => titleCase(p.property_type)],
    ["Configuration", (p) => bhkLabel(p.bedrooms, p.property_type)],
    ["Bathrooms", (p) => p.bathrooms],
    ["Area", (p) => formatArea(p.area_sqft), (p) => p.area_sqft === largest],
    ["Price per sq ft", (p) => `₹${pricePerSqft(p.price, p.area_sqft).toLocaleString("en-IN")}`, (p) => sameListing && pricePerSqft(p.price, p.area_sqft) === lowestPsf],
    ["Furnishing", (p) => titleCase(p.furnishing_status)],
    ["Status", (p) => titleCase(p.status)],
    ["Amenities", (p) => (p.amenities.length ? p.amenities.map((a) => a.name).join(", ") : "—")],
  ];

  return (
    <div className="container py-10">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-3xl font-bold">Compare properties</h1>
        <Button variant="outline" onClick={clear}>Clear all</Button>
      </div>
      <div className="relative overflow-x-auto rounded-xl border bg-card shadow-card">
        <table className="w-full min-w-[640px] text-sm">
          <caption className="sr-only">Side-by-side property comparison</caption>
          <thead>
            <tr>
              <th scope="col" className="w-40 p-4 text-left text-muted-foreground">Property</th>
              {data.map((p) => (
                <th scope="col" key={p.id} className="relative min-w-[200px] p-4 text-left align-top">
                  <button onClick={() => remove(p.id)} aria-label={`Remove ${p.title} from comparison`} className="absolute right-2 top-2 rounded-full p-1 hover:bg-secondary"><X className="size-4" /></button>
                  <img {...photo(p.primary_image_url ?? "/photos/exterior-apartment-1.jpg", "(min-width: 1024px) 25vw, 50vw")} alt="" loading="lazy" className="mb-3 aspect-[4/3] w-full rounded-lg object-cover" />
                  <Link to={`/properties/${p.id}`} className="text-base font-semibold hover:underline">{p.title}</Link>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, render, isBest]) => (
              <tr key={label} className="border-t">
                <th scope="row" className="p-4 text-left font-medium text-muted-foreground">{label}</th>
                {data.map((p) => (
                  <td key={p.id} className={`p-4 ${isBest?.(p) ? "bg-emerald-50 font-medium text-emerald-900" : ""}`}>
                    {render(p)} {isBest?.(p) && <Trophy className="ml-1 inline size-3.5" aria-label="Best value" />}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {ids.length !== data.length && <p className="mt-3 text-sm text-muted-foreground">Some selected listings are no longer public and were left out.</p>}
    </div>
  );
}
