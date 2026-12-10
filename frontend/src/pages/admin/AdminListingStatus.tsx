import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ErrorState, ListSkeleton } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { useDocumentTitle } from "@/hooks/queries";
import { api } from "@/lib/api";
import { formatPrice, titleCase } from "@/lib/format";
import type { ListingStatus, PropertyPage } from "@/types";
import { StatusSelect, STATUSES } from "./AdminProperties";

function Column({ status }: { status: ListingStatus }) {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["manage-properties", "board", status],
    queryFn: () => api<PropertyPage>("/api/v1/properties", { params: { manage: true, status, page_size: 5, sort: "newest" } }),
  });
  return (
    <section aria-labelledby={`col-${status}`} className="w-72 shrink-0 rounded-xl border bg-secondary/50 p-3">
      <div className="mb-3 flex items-center justify-between"><h2 id={`col-${status}`} className="font-serif text-base font-semibold">{titleCase(status)}</h2><Badge variant="outline">{data?.total ?? "…"}</Badge></div>
      {isLoading ? <ListSkeleton rows={2} /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : data?.items.length === 0 ? <p className="py-6 text-center text-xs text-muted-foreground">No listings</p> : (
        <ul className="space-y-2">{data?.items.map((p) => (
          <li key={p.id} className="rounded-lg border bg-card p-3 shadow-sm">
            <Link to={`/properties/${p.id}`} className="line-clamp-2 text-sm font-medium hover:underline">{p.title}</Link>
            <p className="mb-2 mt-0.5 text-xs text-muted-foreground">{p.locality.name} · {formatPrice(p.price, p.listing_type)}</p>
            <StatusSelect property={p} compact />
          </li>
        ))}</ul>
      )}
      {data && data.total > data.items.length && <Link to="/admin/properties" className="mt-2 block text-center text-xs font-medium text-primary hover:underline">+{data.total - data.items.length} more</Link>}
    </section>
  );
}

export default function AdminListingStatus() {
  useDocumentTitle("Listing status");
  return (
    <div className="space-y-6">
      <div><h1 className="text-3xl font-bold">Listing status</h1><p className="text-muted-foreground">Move listings through their lifecycle. Only Active and Under offer listings appear in public search.</p></div>
      <div className="flex gap-4 overflow-x-auto pb-3">{STATUSES.map((s) => <Column key={s} status={s} />)}</div>
    </div>
  );
}
