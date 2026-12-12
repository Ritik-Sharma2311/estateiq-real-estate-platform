import { useQuery } from "@tanstack/react-query";
import { LocateFixed, Map as MapIcon, LayoutGrid, SlidersHorizontal, X } from "lucide-react";
import { lazy, Suspense, useCallback, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { ActiveFilters, chipsFor } from "@/components/ActiveFilters";
import { EMPTY_FILTERS, FilterPanel, filtersFromParams, type Filters } from "@/components/FilterPanel";
import { Pagination } from "@/components/Pagination";
import { PropertyCard } from "@/components/PropertyCard";
import { SmartSearchBar } from "@/components/SmartSearchBar";
import { CardGridSkeleton, EmptyState, ErrorState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocumentTitle, useFavoriteToggle, useLocalities } from "@/hooks/queries";
import { api } from "@/lib/api";
import type { PropertyPage } from "@/types";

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
  const sort = params.get("sort") ?? (params.get("near") ? "distance" : "newest");
  const view = params.get("view") === "map" ? "map" : "list";
  const near = params.get("near");
  const [lat, lon] = near ? near.split(",").map(Number) : [];
  const hasNear = Boolean(near) && Number.isFinite(lat) && Number.isFinite(lon);
  const { data: localities } = useLocalities();
  const [hovered, setHovered] = useState<string | null>(null);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const { isFavorite, toggle } = useFavoriteToggle();

  const queryParams = useMemo(() => {
    const q: Record<string, string | number | string[]> = { page, page_size: PAGE_SIZE, sort: hasNear || sort !== "distance" ? sort : "newest" };
    if (hasNear) Object.assign(q, { near_lat: lat, near_lon: lon, radius_m: 3000 });
    (Object.keys(EMPTY_FILTERS) as (keyof Filters)[]).forEach((k) => {
      const v = filters[k];
      if (Array.isArray(v) ? v.length : v) q[k] = v;
    });
    return q;
  }, [filters, page, sort, hasNear, lat, lon]);

  const search = useQuery({
    queryKey: ["properties", queryParams],
    queryFn: () => api<PropertyPage>("/api/v1/properties", { params: queryParams, auth: false }),
    placeholderData: (prev) => prev,
    staleTime: 30_000,
  });

  const update = useCallback((patch: Partial<Filters>) => setParams((p) => applyPatch(p, patch), { replace: true }), [setParams]);
  const setParam = (key: string, value: string | null) =>
    setParams((p) => {
      const next = new URLSearchParams(p);
      if (value) next.set(key, value);
      else next.delete(key);
      if (key !== "page" && key !== "view") next.delete("page");
      return next;
    });
  // Clear every filter but keep the view (list/map) and sort the visitor chose.
  const reset = () =>
    setParams((p) => {
      const next = new URLSearchParams();
      ["view", "sort"].forEach((k) => p.get(k) && next.set(k, p.get(k)!));
      return next;
    }, { replace: true });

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

  const names = new Map((localities ?? []).map((l) => [l.slug, l.name]));
  const chips = chipsFor(filters, (slug) => names.get(slug) ?? slug, (slug) => !localities || names.has(slug));
  const unknown = search.data?.unknown_localities ?? [];
  const panel = <FilterPanel value={filters} onChange={update} onReset={reset} />;

  return (
    <>
    <div className="relative isolate overflow-hidden bg-primary text-white">
      <div className="bg-grain absolute inset-0 -z-10" />
      <div className="absolute -right-20 -top-24 -z-10 size-72 rounded-full bg-accent/30 blur-3xl" />
      <div className="container py-8 md:py-10">
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-gold">Search homes</p>
        <h1 className="mt-1 font-display text-3xl font-bold md:text-4xl">Find your place in Delhi NCR</h1>
        <div className="mt-5 max-w-3xl rounded-2xl bg-white p-2.5 shadow-xl"><SmartSearchBar compact /></div>
      </div>
    </div>
    <div className="container py-6 md:py-8">
      <div className="grid gap-8 lg:grid-cols-[280px_1fr]">
        <aside className="hidden lg:block"><div className="sticky top-20 max-h-[calc(100vh-6rem)] overflow-y-auto rounded-xl border bg-card p-5 shadow-card">{panel}</div></aside>

        <section aria-labelledby="results-h">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 id="results-h" data-testid="result-count" className="font-display text-2xl font-bold" aria-live="polite">{search.isLoading ? "Searching…" : `${search.data?.total ?? 0} ${search.data?.total === 1 ? "home" : "homes"} found`}{search.isFetching && !search.isLoading && <span className="ml-2 inline-block size-2 animate-pulse rounded-full bg-accent align-middle" aria-label="Updating" />}</h2>
              {hasNear && (
                <button onClick={() => setParam("near", null)} className="mt-1 inline-flex items-center gap-1 rounded-full bg-accent/15 px-3 py-1 text-xs font-medium text-accent">
                  Within 3 km of the selected area <X className="size-3" aria-label="Clear area" />
                </button>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" className="lg:hidden" onClick={() => setFiltersOpen(true)}>
                <SlidersHorizontal /> Filters{activeCount > 0 && ` (${activeCount})`}
              </Button>
              <Button variant="outline" onClick={useMyLocation}><LocateFixed /> Near me</Button>
              <Select aria-label="Sort results" className="w-44" value={sort} onChange={(e) => setParam("sort", e.target.value === (hasNear ? "distance" : "newest") ? null : e.target.value)}>
                {(hasNear ? [["distance", "Nearest first"], ...SORTS] : SORTS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
              <div className="flex rounded-lg border bg-card p-0.5" role="group" aria-label="Result view">
                <Button size="sm" variant={view === "list" ? "default" : "ghost"} onClick={() => setParam("view", null)} aria-pressed={view === "list"}><LayoutGrid /> List</Button>
                <Button size="sm" variant={view === "map" ? "default" : "ghost"} onClick={() => setParam("view", "map")} aria-pressed={view === "map"}><MapIcon /> Map</Button>
              </div>
            </div>
          </div>

          {(chips.length > 0 || unknown.length > 0) && (
            <div className="mb-5 space-y-3">
              <ActiveFilters chips={chips} onRemove={update} onClear={reset} />
              {unknown.length > 0 && (
                <p role="status" data-testid="unknown-place" className="rounded-lg border border-amber-300/60 bg-amber-50 px-3 py-2 text-sm text-amber-900">
                  We don’t have any listings in <strong>{unknown.join(", ")}</strong> yet. We cover {(localities ?? []).map((l) => l.name).join(", ")}.
                </p>
              )}
            </div>
          )}
          {search.isLoading ? <CardGridSkeleton /> : search.error ? <ErrorState error={search.error} onRetry={() => search.refetch()} /> : items.length === 0 ? (
            <EmptyState title="No homes match these filters" description={chips.length > 1 ? "Nothing satisfies all of these at once. Remove one below to widen the search." : "Try a different area or budget."} action={<div className="flex flex-wrap justify-center gap-2">{chips.slice(0, 4).map((c) => <Button key={c.key} size="sm" variant="outline" onClick={() => update(c.patch)}>Remove {c.label}</Button>)}<Button size="sm" onClick={reset}>Clear all filters</Button></div>} />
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
          <div className="mt-8"><Pagination page={page} totalPages={search.data?.total_pages ?? 1} onChange={(p) => { setParam("page", p > 1 ? String(p) : null); window.scrollTo({ top: 0, behavior: "smooth" }); }} /></div>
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
    </>
  );
}
