import { useQuery } from "@tanstack/react-query";
import { LocateFixed, Map as MapIcon, LayoutGrid, SlidersHorizontal, X } from "lucide-react";
import { lazy, Suspense, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { EMPTY_FILTERS, FilterPanel, filtersFromParams, type Filters } from "@/components/FilterPanel";
import { Pagination } from "@/components/Pagination";
import { PropertyCard } from "@/components/PropertyCard";
import { SmartSearchBar } from "@/components/SmartSearchBar";
import { CardGridSkeleton, EmptyState, ErrorState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocumentTitle, useFavoriteToggle } from "@/hooks/queries";
import { api } from "@/lib/api";
import type { PropertyPage, PropertySummary } from "@/types";

const PropertyMap = lazy(() => import("@/components/PropertyMap"));
const PAGE_SIZE = 12;
const SORTS = [["newest", "Newest first"], ["price_asc", "Price: low to high"], ["price_desc", "Price: high to low"], ["area_desc", "Largest area"]];

function applyPatch(params: URLSearchParams, patch: Partial<Filters>): URLSearchParams {
  const next = new URLSearchParams(params);
  for (const [key, value] of Object.entries(patch)) {
    next.delete(key);
    if (Array.isArray(value)) value.forEach((v) => next.append(key, v));
    else if (value) next.set(key, value);
  }
  next.delete("page");
  return next;
}

export default function Listings() {
  useDocumentTitle("Search properties");
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => filtersFromParams(params), [params]);
  const page = Math.max(1, Number(params.get("page") ?? 1));
  const sort = params.get("sort") ?? "newest";
  const view = params.get("view") === "map" ? "map" : "list";
  const near = params.get("near");
  const [lat, lon] = near ? near.split(",").map(Number) : [];
  const [hovered, setHovered] = useState<string | null>(null);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const { isFavorite, toggle } = useFavoriteToggle();

  const queryParams = useMemo(() => {
    const q: Record<string, string | number | string[]> = { page, page_size: PAGE_SIZE, sort };
    (Object.keys(EMPTY_FILTERS) as (keyof Filters)[]).forEach((k) => {
      const v = filters[k];
      if (Array.isArray(v) ? v.length : v) q[k] = v;
    });
    return q;
  }, [filters, page, sort]);

  const search = useQuery({
    queryKey: ["properties", near ?? queryParams],
    queryFn: async (): Promise<PropertyPage> => {
      if (near && Number.isFinite(lat) && Number.isFinite(lon)) {
        const items = await api<PropertySummary[]>("/api/v1/properties/nearby", { params: { lat, lon, radius_m: 3000, limit: 24, listing_type: filters.listing_type }, auth: false });
        return { items, total: items.length, page: 1, page_size: items.length, total_pages: 1, next_cursor: null };
      }
      return api<PropertyPage>("/api/v1/properties", { params: queryParams, auth: false });
    },
    placeholderData: (prev) => prev,
  });

  const update = (patch: Partial<Filters>) => setParams((p) => applyPatch(p, patch), { replace: true });
  const setParam = (key: string, value: string | null) =>
    setParams((p) => {
      const next = new URLSearchParams(p);
      if (value) next.set(key, value);
      else next.delete(key);
      if (key !== "page" && key !== "view") next.delete("page");
      return next;
    });
  const reset = () => setParams(new URLSearchParams(), { replace: true });

  const useMyLocation = () => {
    if (!navigator.geolocation) return toast.error("Location is not available in this browser");
    navigator.geolocation.getCurrentPosition(
      (pos) => setParam("near", `${pos.coords.latitude.toFixed(5)},${pos.coords.longitude.toFixed(5)}`),
      () => toast.error("We couldn't read your location. Use “Search this area” on the map instead."),
      { timeout: 8000 },
    );
  };

  const items = search.data?.items ?? [];
  const points = items.map((p) => ({ id: p.id, lat: p.latitude, lon: p.longitude, label: p.title, price: p.price, listing: p.listing_type }));
  const activeCount = filters.property_type.length + filters.bedrooms.length + filters.locality.length + [filters.q, filters.listing_type, filters.min_price, filters.max_price, filters.furnishing_status].filter(Boolean).length;

  const panel = <FilterPanel value={filters} onChange={update} onReset={reset} />;

  return (
    <div className="container py-8">
      <div className="mb-6"><SmartSearchBar compact /></div>
      <div className="grid gap-8 lg:grid-cols-[280px_1fr]">
        <aside className="hidden lg:block"><div className="sticky top-24 rounded-xl border bg-card p-5 shadow-card">{panel}</div></aside>

        <section aria-labelledby="results-h">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 id="results-h" className="text-2xl font-bold">{search.isLoading ? "Searching…" : `${search.data?.total ?? 0} ${search.data?.total === 1 ? "home" : "homes"} found`}</h1>
              {near && (
                <button onClick={() => setParam("near", null)} className="mt-1 inline-flex items-center gap-1 rounded-full bg-accent/20 px-3 py-1 text-xs font-medium">
                  Within 3 km of the selected area <X className="size-3" aria-label="Clear area" />
                </button>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" className="lg:hidden" onClick={() => setFiltersOpen(true)}>
                <SlidersHorizontal /> Filters{activeCount > 0 && ` (${activeCount})`}
              </Button>
              <Button variant="outline" onClick={useMyLocation}><LocateFixed /> Near me</Button>
              <Select aria-label="Sort results" className="w-44" value={sort} onChange={(e) => setParam("sort", e.target.value === "newest" ? null : e.target.value)}>
                {SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
              <div className="flex rounded-lg border bg-card p-0.5" role="group" aria-label="Result view">
                <Button size="sm" variant={view === "list" ? "default" : "ghost"} onClick={() => setParam("view", null)} aria-pressed={view === "list"}><LayoutGrid /> List</Button>
                <Button size="sm" variant={view === "map" ? "default" : "ghost"} onClick={() => setParam("view", "map")} aria-pressed={view === "map"}><MapIcon /> Map</Button>
              </div>
            </div>
          </div>

          {search.isLoading ? <CardGridSkeleton /> : search.error ? <ErrorState error={search.error} onRetry={() => search.refetch()} /> : items.length === 0 ? (
            <EmptyState title="No homes match these filters" description="Try widening your budget, removing a filter, or searching a nearby locality." action={<Button onClick={reset}>Clear all filters</Button>} />
          ) : (
            <div className={view === "map" ? "grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]" : ""}>
              <div className={view === "map" ? "grid max-h-[75vh] gap-4 overflow-y-auto pr-1 sm:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2" : "grid gap-5 sm:grid-cols-2 xl:grid-cols-3"} data-testid="results">
                {items.map((p) => <PropertyCard key={p.id} property={p} isFavorite={isFavorite(p.id)} onToggleFavorite={toggle} highlighted={hovered === p.id} onHover={setHovered} />)}
              </div>
              {view === "map" && (
                <Suspense fallback={<Skeleton className="h-[75vh] w-full" />}>
                  <PropertyMap
                    points={points}
                    highlightedId={hovered}
                    onSelect={(id) => {
                      setHovered(id);
                      document.getElementById(`property-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
                    }}
                    onSearchArea={({ lat, lon }) => setParam("near", `${lat.toFixed(5)},${lon.toFixed(5)}`)}
                    className="sticky top-24 h-[75vh]"
                  />
                </Suspense>
              )}
            </div>
          )}
          {!near && <div className="mt-8"><Pagination page={page} totalPages={search.data?.total_pages ?? 1} onChange={(p) => { setParam("page", p > 1 ? String(p) : null); window.scrollTo({ top: 0, behavior: "smooth" }); }} /></div>}
        </section>
      </div>

      <Dialog open={filtersOpen} onOpenChange={setFiltersOpen}>
        <DialogContent className="max-w-md">
          <DialogTitle className="sr-only">Filters</DialogTitle>
          <DialogDescription className="sr-only">Refine the property search</DialogDescription>
          {panel}
          <Button className="mt-6 w-full" onClick={() => setFiltersOpen(false)}>Show {search.data?.total ?? 0} homes</Button>
        </DialogContent>
      </Dialog>
    </div>
  );
}
