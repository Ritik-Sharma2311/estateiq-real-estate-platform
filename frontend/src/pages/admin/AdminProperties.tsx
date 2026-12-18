import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImagePlus, Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import type { z } from "zod";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Pagination } from "@/components/Pagination";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input, Select, Textarea } from "@/components/ui/input";
import { FieldError, Label } from "@/components/ui/label";
import { useAmenities, useDocumentTitle, useLocalities } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { formatPrice, PROPERTY_TYPES, titleCase } from "@/lib/format";
import { propertySchema } from "@/lib/schemas";
import type { ListingStatus, PropertyDetail, PropertyPage, PropertySummary } from "@/types";

export const STATUSES: ListingStatus[] = ["DRAFT", "ACTIVE", "UNDER_OFFER", "SOLD", "RENTED", "ARCHIVED"];
type FormIn = z.input<typeof propertySchema>;
type FormOut = z.output<typeof propertySchema>;

const BLANK: FormIn = { title: "", description: "", property_type: "APARTMENT", listing_type: "SALE", price: "" as unknown as number, area_sqft: "" as unknown as number, bedrooms: 2, bathrooms: 2, furnishing_status: "UNFURNISHED", locality_id: "", address: "", latitude: 28.6, longitude: 77.1, status: "DRAFT", amenity_ids: [] };

function ImageManager({ property }: { property: PropertyDetail }) {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["admin-property", property.id] }); qc.invalidateQueries({ queryKey: ["manage-properties"] }); };
  const upload = useMutation({
    mutationFn: (file: File) => { const form = new FormData(); form.append("file", file); form.append("alt_text", property.title); return api(`/api/v1/properties/${property.id}/images`, { method: "POST", form }); },
    onSuccess: () => { toast.success("Photo uploaded"); refresh(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/api/v1/properties/${property.id}/images/${id}`, { method: "DELETE" }),
    onSuccess: () => { toast.success("Photo removed"); refresh(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="space-y-3 border-t pt-4">
      <div className="flex items-center justify-between"><h3 className="text-sm font-semibold">Photos ({property.images.length}/12)</h3>
        <Button type="button" size="sm" variant="outline" disabled={upload.isPending} onClick={() => input.current?.click()}><ImagePlus /> {upload.isPending ? "Uploading…" : "Add photo"}</Button>
        <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" aria-label="Upload photo" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ""; }} />
      </div>
      <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4">
        {property.images.map((img) => (
          <li key={img.id} className="group relative overflow-hidden rounded-lg border"><img src={img.url} alt={img.alt_text} className="aspect-[4/3] w-full object-cover" />
            <button type="button" aria-label="Delete photo" onClick={() => remove.mutate(img.id)} className="absolute right-1 top-1 rounded-full bg-white/90 p-1 opacity-0 shadow transition group-hover:opacity-100 focus:opacity-100"><Trash2 className="size-3.5 text-destructive" /></button>
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted-foreground">JPEG, PNG or WebP, up to 5 MB each.</p>
    </div>
  );
}

function PropertyFormDialog({ open, onClose, propertyId }: { open: boolean; onClose: () => void; propertyId: string | null }) {
  const qc = useQueryClient();
  const { data: localities } = useLocalities();
  const { data: amenities } = useAmenities();
  const existing = useQuery({ queryKey: ["admin-property", propertyId], queryFn: () => api<PropertyDetail>(`/api/v1/properties/${propertyId}`), enabled: !!propertyId && open });
  const form = useForm<FormIn, unknown, FormOut>({ resolver: zodResolver(propertySchema), defaultValues: BLANK });
  useEffect(() => {
    if (!open) return;
    const p = existing.data;
    form.reset(propertyId && p ? { title: p.title, description: p.description, property_type: p.property_type, listing_type: p.listing_type, price: Number(p.price), area_sqft: p.area_sqft, bedrooms: p.bedrooms, bathrooms: p.bathrooms, furnishing_status: p.furnishing_status, locality_id: p.locality.id, address: p.address, latitude: p.latitude, longitude: p.longitude, status: p.status, amenity_ids: p.amenities.map((a) => a.id) } : BLANK);
  }, [open, propertyId, existing.data, form]);
  const save = useMutation({
    mutationFn: (v: FormOut) => propertyId ? api<PropertyDetail>(`/api/v1/properties/${propertyId}`, { method: "PATCH", body: v }) : api<PropertyDetail>("/api/v1/properties", { method: "POST", body: v }),
    onSuccess: (p) => { toast.success(propertyId ? "Listing updated" : "Listing created — add photos next"); qc.invalidateQueries({ queryKey: ["manage-properties"] }); qc.invalidateQueries({ queryKey: ["admin"] }); qc.setQueryData(["admin-property", p.id], p); if (!propertyId) onClose(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const e = form.formState.errors;
  const selected = form.watch("amenity_ids");
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader><DialogTitle>{propertyId ? "Edit listing" : "New listing"}</DialogTitle><DialogDescription>All fields marked required must be completed before saving.</DialogDescription></DialogHeader>
        {propertyId && existing.isLoading ? <ListSkeleton rows={4} /> : (
          <form onSubmit={form.handleSubmit((v) => save.mutate(v))} className="space-y-4" noValidate>
            <div><Label htmlFor="f-title">Title</Label><Input id="f-title" aria-invalid={!!e.title} {...form.register("title")} /><FieldError message={e.title?.message} /></div>
            <div><Label htmlFor="f-desc">Description</Label><Textarea id="f-desc" rows={3} aria-invalid={!!e.description} {...form.register("description")} /><FieldError message={e.description?.message} /></div>
            <div className="grid gap-4 sm:grid-cols-3">
              <div><Label htmlFor="f-ltype">Listing</Label><Select id="f-ltype" {...form.register("listing_type")}><option value="SALE">For sale</option><option value="RENT">For rent</option></Select></div>
              <div><Label htmlFor="f-ptype">Property type</Label><Select id="f-ptype" {...form.register("property_type")}>{PROPERTY_TYPES.map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</Select></div>
              <div><Label htmlFor="f-status">Status</Label><Select id="f-status" {...form.register("status")}>{STATUSES.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select></div>
            </div>
            <div className="grid gap-4 sm:grid-cols-4">
              <div className="sm:col-span-2"><Label htmlFor="f-price">Price (₹)</Label><Input id="f-price" type="number" step="0.01" aria-invalid={!!e.price} {...form.register("price")} /><FieldError message={e.price?.message} /></div>
              <div><Label htmlFor="f-area">Area (sq ft)</Label><Input id="f-area" type="number" aria-invalid={!!e.area_sqft} {...form.register("area_sqft")} /><FieldError message={e.area_sqft?.message} /></div>
              <div><Label htmlFor="f-furn">Furnishing</Label><Select id="f-furn" {...form.register("furnishing_status")}><option value="UNFURNISHED">Unfurnished</option><option value="SEMI_FURNISHED">Semi-furnished</option><option value="FURNISHED">Furnished</option></Select></div>
              <div><Label htmlFor="f-bed">Bedrooms</Label><Input id="f-bed" type="number" min={0} max={10} {...form.register("bedrooms")} /></div>
              <div><Label htmlFor="f-bath">Bathrooms</Label><Input id="f-bath" type="number" min={0} max={10} {...form.register("bathrooms")} /></div>
              <div className="sm:col-span-2"><Label htmlFor="f-loc">Locality</Label><Select id="f-loc" aria-invalid={!!e.locality_id} {...form.register("locality_id")}><option value="">Select…</option>{localities?.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</Select><FieldError message={e.locality_id?.message} /></div>
            </div>
            <div><Label htmlFor="f-addr">Address</Label><Input id="f-addr" aria-invalid={!!e.address} {...form.register("address")} /><FieldError message={e.address?.message} /></div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div><Label htmlFor="f-lat">Latitude</Label><Input id="f-lat" type="number" step="any" aria-invalid={!!e.latitude} {...form.register("latitude")} /><FieldError message={e.latitude?.message} /></div>
              <div><Label htmlFor="f-lon">Longitude</Label><Input id="f-lon" type="number" step="any" aria-invalid={!!e.longitude} {...form.register("longitude")} /><FieldError message={e.longitude?.message} /></div>
            </div>
            <fieldset><legend className="mb-2 text-sm font-medium">Amenities</legend>
              <div className="flex flex-wrap gap-2">{amenities?.map((a) => { const on = selected.includes(a.id); return <button key={a.id} type="button" aria-pressed={on} onClick={() => form.setValue("amenity_ids", on ? selected.filter((i) => i !== a.id) : [...selected, a.id], { shouldDirty: true })} className={`rounded-full border px-3 py-1 text-xs font-medium ${on ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-secondary"}`}>{a.name}</button>; })}</div>
            </fieldset>
            {existing.data && propertyId && <ImageManager property={existing.data} />}
            <DialogFooter><Button type="button" variant="outline" onClick={onClose}>Close</Button><Button type="submit" disabled={save.isPending}>{save.isPending ? "Saving…" : propertyId ? "Save changes" : "Create listing"}</Button></DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

export function StatusSelect({ property, compact }: { property: PropertySummary; compact?: boolean }) {
  const qc = useQueryClient();
  const mutation = useMutation({
    mutationFn: (status: string) => api(`/api/v1/properties/${property.id}`, { method: "PATCH", body: { status } }),
    onSuccess: () => { toast.success("Listing status updated"); qc.invalidateQueries({ queryKey: ["manage-properties"] }); qc.invalidateQueries({ queryKey: ["admin"] }); qc.invalidateQueries({ queryKey: ["property", property.id] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Select aria-label={`Status for ${property.title}`} className={compact ? "h-8 w-36 text-xs" : "w-40"} value={property.status} disabled={mutation.isPending} onChange={(e) => mutation.mutate(e.target.value)}>
      {STATUSES.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}
    </Select>
  );
}

export default function AdminProperties() {
  useDocumentTitle("Manage properties");
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<string | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<PropertySummary | null>(null);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["manage-properties", q, status, page],
    queryFn: () => api<PropertyPage>("/api/v1/properties", { params: { manage: true, q, status, page, page_size: 10, sort: "newest" } }),
    placeholderData: (p) => p,
  });
  const del = useMutation({
    mutationFn: (id: string) => api(`/api/v1/properties/${id}`, { method: "DELETE" }),
    onSuccess: () => { toast.success("Listing deleted"); setDeleting(null); qc.invalidateQueries({ queryKey: ["manage-properties"] }); qc.invalidateQueries({ queryKey: ["admin"] }); },
    onError: (e) => { toast.error(errorMessage(e)); setDeleting(null); },
  });
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3"><h1 className="text-3xl font-bold">Properties</h1><Button onClick={() => setEditing(null)}><Plus /> New listing</Button></div>
      <div className="flex flex-wrap gap-3">
        <Input aria-label="Search listings" placeholder="Search title or address…" className="max-w-xs" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select aria-label="Filter by status" className="w-44" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select>
      </div>
      {isLoading ? <ListSkeleton rows={6} /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : !data?.items.length ? <EmptyState title="No listings found" description="Create your first listing or adjust the filters." action={<Button onClick={() => setEditing(null)}>New listing</Button>} /> : (
        <div className="relative overflow-x-auto rounded-xl border bg-card shadow-card">
          <table className="w-full min-w-[720px] text-sm">
            <caption className="sr-only">Property listings</caption>
            <thead className="bg-secondary/60 text-left text-xs uppercase text-muted-foreground"><tr><th scope="col" className="p-3">Listing</th><th scope="col" className="p-3">Type</th><th scope="col" className="p-3">Price</th><th scope="col" className="p-3">Status</th><th scope="col" className="p-3 text-right">Actions</th></tr></thead>
            <tbody>{data.items.map((p) => (
              <tr key={p.id} className="border-t" data-testid="property-row">
                <td className="p-3"><Link to={`/properties/${p.id}`} className="font-medium hover:underline">{p.title}</Link><p className="text-xs text-muted-foreground">{p.locality.name}{p.is_demo ? " · demo" : ""}</p></td>
                <td className="p-3 text-muted-foreground">{p.listing_type === "SALE" ? "Sale" : "Rent"} · {titleCase(p.property_type)}</td>
                <td className="p-3 font-medium">{formatPrice(p.price, p.listing_type)}</td>
                <td className="p-3"><StatusSelect property={p} compact /></td>
                <td className="p-3 text-right"><Button size="icon" variant="ghost" aria-label={`Edit ${p.title}`} onClick={() => setEditing(p.id)}><Pencil /></Button><Button size="icon" variant="ghost" aria-label={`Delete ${p.title}`} onClick={() => setDeleting(p)}><Trash2 className="text-destructive" /></Button></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Pagination page={page} totalPages={data?.total_pages ?? 1} onChange={setPage} />
      <PropertyFormDialog open={editing !== undefined} propertyId={editing ?? null} onClose={() => setEditing(undefined)} />
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title="Delete this listing?" description={<>“{deleting?.title}” and its photos will be permanently removed. This cannot be undone.</>} confirmLabel="Delete listing" destructive loading={del.isPending} onConfirm={() => deleting && del.mutate(deleting.id)} />
    </div>
  );
}
