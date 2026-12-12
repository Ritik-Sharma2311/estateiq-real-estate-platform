import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeftRight, Bath, Bot, BedDouble, CalendarClock, Eye, Heart, MapPin, Maximize, MessageCircle, Sofa, UserRound } from "lucide-react";
import { lazy, Suspense } from "react";
import { useForm } from "react-hook-form";
import { Link, useLocation, useParams } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";
import { AskProperty } from "@/components/AskProperty";
import { PriceCheckCard } from "@/components/PriceCheckCard";
import { PropertyCard } from "@/components/PropertyCard";
import { PropertyGallery } from "@/components/PropertyGallery";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { FieldError, Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocumentTitle, useFavoriteToggle } from "@/hooks/queries";
import { api, ApiError, errorMessage } from "@/lib/api";
import { bhkLabel, formatArea, formatDate, formatPrice, pricePerSqft, titleCase } from "@/lib/format";
import { enquirySchema, guestEnquirySchema, type EnquiryValues, type GuestEnquiryValues } from "@/lib/schemas";
import { useAuth } from "@/stores/auth";
import { useCompare } from "@/stores/compare";
import type { Enquiry, EnquiryDetail, MayaChannels, PropertyDetail as Detail, PropertySummary } from "@/types";

const PropertyMap = lazy(() => import("@/components/PropertyMap"));

function GuestEnquiry({ property }: { property: Detail }) {
  const form = useForm<GuestEnquiryValues>({ resolver: zodResolver(guestEnquirySchema), defaultValues: { name: "", phone: "" } });
  const mutation = useMutation({
    mutationFn: (v: GuestEnquiryValues) => api<Enquiry>("/api/v1/enquiries/guest", { method: "POST", auth: false, body: { property_id: property.id, name: v.name, phone: v.phone, source: "WEB" } }),
    onError: (err) => toast.error(errorMessage(err)),
  });
  if (mutation.isSuccess) {
    return <p className="rounded-lg bg-emerald-50 p-4 text-sm text-emerald-900" data-testid="guest-enquiry-done">Thanks {form.getValues("name").split(" ")[0]}! {property.agent_name} will call you on {form.getValues("phone")}.</p>;
  }
  return (
    <form onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="space-y-3" noValidate data-testid="guest-enquiry">
      <p className="text-sm text-muted-foreground">No account needed. Leave your number and the agent will call you back.</p>
      <div>
        <Label htmlFor="guest-name">Your name</Label>
        <Input id="guest-name" autoComplete="name" aria-invalid={!!form.formState.errors.name} {...form.register("name")} />
        <FieldError message={form.formState.errors.name?.message} />
      </div>
      <div>
        <Label htmlFor="guest-phone">Phone number</Label>
        <Input id="guest-phone" type="tel" autoComplete="tel" aria-invalid={!!form.formState.errors.phone} {...form.register("phone")} />
        <FieldError message={form.formState.errors.phone?.message} />
      </div>
      <Button type="submit" className="w-full" disabled={mutation.isPending}>{mutation.isPending ? "Sending…" : "Request a call back"}</Button>
    </form>
  );
}

function QuickChannels({ property }: { property: Detail }) {
  const { data } = useQuery({ queryKey: ["maya-channels"], queryFn: () => api<MayaChannels>("/api/v1/agent/channels", { auth: false }), staleTime: 300_000 });
  const text = encodeURIComponent(`Hi, I'm interested in "${property.title}" (${window.location.origin}/properties/${property.id}). Is it still available?`);
  const wa = `https://wa.me/${data?.whatsapp_number ?? ""}?text=${text}`;
  return (
    <div className="mt-4 grid gap-2 border-t pt-4">
      <Button variant="outline" className="w-full" asChild><a href={wa} target="_blank" rel="noreferrer" data-testid="whatsapp-enquiry"><MessageCircle /> Chat on WhatsApp</a></Button>
      <Button variant="outline" className="w-full" onClick={() => window.dispatchEvent(new Event("open-maya"))} data-testid="talk-to-maya"><Bot /> Ask Maya about this home</Button>
    </div>
  );
}

function EnquiryCard({ property }: { property: Detail }) {
  const user = useAuth((s) => s.user);
  const location = useLocation();
  const form = useForm<EnquiryValues>({
    resolver: zodResolver(enquirySchema),
    defaultValues: { message: `Hi, I'm interested in "${property.title}". Is it still available?`, phone: user?.phone ?? "", preferred_contact: "EMAIL" },
  });
  const mutation = useMutation({
    mutationFn: (v: EnquiryValues) => api<EnquiryDetail>("/api/v1/enquiries", { method: "POST", body: { property_id: property.id, message: v.message, phone: v.phone || null, preferred_contact: v.preferred_contact } }),
    onSuccess: () => toast.success("Enquiry sent. The agent will get back to you soon."),
    onError: (err) => toast.error(err instanceof ApiError && err.code === "duplicate_enquiry" ? "You already have an open enquiry for this property." : errorMessage(err)),
  });
  const closed = !["ACTIVE", "UNDER_OFFER"].includes(property.status);

  return (
    <Card className="sticky top-24">
      <CardHeader>
        <CardTitle>Enquire about this home</CardTitle>
        <p className="flex items-center gap-1.5 text-sm text-muted-foreground"><UserRound className="size-4" /> Listed by {property.agent_name}</p>
      </CardHeader>
      <CardContent>
        {closed ? (
          <p className="rounded-lg bg-secondary p-4 text-sm">This listing is {titleCase(property.status).toLowerCase()} and no longer accepting enquiries.</p>
        ) : !user ? (
          <div className="space-y-3">
            <GuestEnquiry property={property} />
            <p className="text-center text-xs text-muted-foreground">Want to track replies and book viewings? <Link className="underline" to="/register" state={{ from: location.pathname }}>Create a free account</Link> or <Link className="underline" to="/login" state={{ from: location.pathname }}>sign in</Link>.</p>
          </div>
        ) : user.role !== "CONSUMER" ? (
          <p className="rounded-lg bg-secondary p-4 text-sm">Enquiries are submitted from consumer accounts. You are signed in as {titleCase(user.role)}.</p>
        ) : mutation.isSuccess ? (
          <div className="space-y-3 text-sm">
            <p className="rounded-lg bg-emerald-50 p-4 text-emerald-900">Thanks! Your enquiry is with the agent.</p>
            <Button className="w-full" asChild><Link to={`/dashboard/enquiries?open=${mutation.data.id}`}><CalendarClock /> Track it &amp; request a viewing</Link></Button>
          </div>
        ) : (
          <form onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="space-y-4" noValidate>
            <div>
              <Label htmlFor="enq-message">Message</Label>
              <Textarea id="enq-message" rows={4} aria-invalid={!!form.formState.errors.message} {...form.register("message")} />
              <FieldError message={form.formState.errors.message?.message} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label htmlFor="enq-phone">Phone (optional)</Label>
                <Input id="enq-phone" type="tel" aria-invalid={!!form.formState.errors.phone} {...form.register("phone")} />
                <FieldError message={form.formState.errors.phone?.message} />
              </div>
              <div>
                <Label htmlFor="enq-contact">Reply by</Label>
                <Select id="enq-contact" {...form.register("preferred_contact")}><option value="EMAIL">Email</option><option value="PHONE">Phone</option></Select>
              </div>
            </div>
            <Button type="submit" className="w-full" disabled={mutation.isPending}>{mutation.isPending ? "Sending…" : "Send enquiry"}</Button>
          </form>
        )}
        {!closed && <QuickChannels property={property} />}
      </CardContent>
    </Card>
  );
}

function Similar({ property }: { property: Detail }) {
  const { isFavorite, toggle } = useFavoriteToggle();
  const { data } = useQuery({
    queryKey: ["nearby", property.id],
    queryFn: () => api<PropertySummary[]>("/api/v1/properties/nearby", { params: { lat: property.latitude, lon: property.longitude, radius_m: 4000, limit: 4, listing_type: property.listing_type }, auth: false }),
    select: (items) => items.filter((p) => p.id !== property.id).slice(0, 3),
  });
  if (!data?.length) return null;
  return (
    <section className="mt-14" aria-labelledby="similar-h">
      <h2 id="similar-h" className="mb-5 text-2xl font-bold">Nearby homes</h2>
      <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">{data.map((p) => <PropertyCard key={p.id} property={p} isFavorite={isFavorite(p.id)} onToggleFavorite={toggle} />)}</div>
    </section>
  );
}

export default function PropertyDetail() {
  const { id = "" } = useParams();
  const { data: p, isLoading, error, refetch } = useQuery({ queryKey: ["property", id], queryFn: () => api<Detail>(`/api/v1/properties/${id}`) });
  const { isFavorite, toggle } = useFavoriteToggle();
  const compared = useCompare((s) => s.ids.includes(id));
  const toggleCompare = useCompare((s) => s.toggle);
  useDocumentTitle(p?.title ?? "Property");

  if (isLoading) return <div className="container space-y-4 py-8"><Skeleton className="h-8 w-1/2" /><Skeleton className="aspect-[16/7] w-full" /></div>;
  if (error instanceof ApiError && error.status === 404) return <div className="container py-16"><EmptyState title="This property is no longer available" description="The listing may have been removed or is not public." action={<Button asChild><Link to="/properties">Browse homes</Link></Button>} /></div>;
  if (error || !p) return <div className="container py-16"><ErrorState error={error} onRetry={() => refetch()} /></div>;

  const history = p.price_history.map((h) => ({ date: formatDate(h.changed_at), price: Number(h.price) }));
  const facts = [
    [BedDouble, bhkLabel(p.bedrooms, p.property_type)], [Bath, `${p.bathrooms} bathrooms`], [Maximize, formatArea(p.area_sqft)],
    [Sofa, titleCase(p.furnishing_status)], [Eye, `${p.view_count} views`],
  ] as const;

  return (
    <div className="container py-8 md:py-10">
      <nav aria-label="Breadcrumb" className="mb-4 text-sm text-muted-foreground"><Link to="/properties" className="hover:underline">Properties</Link> / <Link to={`/properties?locality=${p.locality.slug}`} className="hover:underline">{p.locality.name}</Link></nav>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="mb-2 flex flex-wrap gap-2">
            <Badge variant="primary">{p.listing_type === "SALE" ? "For sale" : "For rent"}</Badge>
            {p.is_demo && <Badge variant="accent">Demo listing – fictional</Badge>}
            <StatusBadge status={p.status} />
          </div>
          <h1 className="text-3xl font-bold md:text-4xl">{p.title}</h1>
          <p className="mt-1 flex items-center gap-1.5 text-muted-foreground"><MapPin className="size-4" /> {p.address}</p>
        </div>
        <div className="text-right">
          <p className="font-display text-4xl font-bold text-primary md:text-5xl">{formatPrice(p.price, p.listing_type)}</p>
          {p.listing_type === "SALE" && <p className="text-sm text-muted-foreground">₹{pricePerSqft(p.price, p.area_sqft).toLocaleString("en-IN")} per sq ft</p>}
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="outline" onClick={() => toggle(p.id)} aria-pressed={isFavorite(p.id)}><Heart className={isFavorite(p.id) ? "fill-red-500 text-red-500" : ""} /> {isFavorite(p.id) ? "Saved" : "Save"}</Button>
            <Button variant={compared ? "default" : "outline"} aria-pressed={compared} onClick={() => { const r = toggleCompare(p.id); if (r === "full") toast.error("You can compare up to 4 properties"); else toast.success(r === "added" ? "Added to compare" : "Removed from compare"); }}><ArrowLeftRight /> {compared ? "In compare" : "Compare"}</Button>
          </div>
        </div>
      </div>

      <div className="grid gap-8 lg:grid-cols-[1fr_380px]">
        <div className="space-y-8">
          <PropertyGallery images={p.images} title={p.title} />
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-5">{facts.map(([Icon, label]) => <li key={label} className="flex items-center gap-2.5 rounded-xl border bg-card p-3 text-sm font-medium shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"><span className="grid size-8 place-items-center rounded-lg bg-primary/[0.07] text-primary"><Icon className="size-4" aria-hidden="true" /></span>{label}</li>)}</ul>
          <section aria-labelledby="about-h"><h2 id="about-h" className="mb-2 text-2xl font-bold">About this home</h2><p className="leading-relaxed text-muted-foreground">{p.description}</p></section>
          {p.amenities.length > 0 && <section aria-labelledby="amen-h"><h2 id="amen-h" className="mb-3 text-2xl font-bold">Amenities</h2><ul className="flex flex-wrap gap-2">{p.amenities.map((a) => <li key={a.id}><Badge variant="outline" className="px-3 py-1 text-sm">{a.name}</Badge></li>)}</ul></section>}
          <section aria-labelledby="loc-h">
            <h2 id="loc-h" className="mb-3 text-2xl font-bold">Location</h2>
            <Suspense fallback={<Skeleton className="h-72 w-full" />}>
              <PropertyMap points={[{ id: p.id, lat: p.latitude, lon: p.longitude, label: p.title, price: p.price, listing: p.listing_type }]} className="h-72" />
            </Suspense>
          </section>
          <PriceCheckCard propertyId={p.id} listing={p.listing_type} />
          <AskProperty propertyId={p.id} />
          {history.length > 1 && (
            <section aria-labelledby="hist-h"><h2 id="hist-h" className="mb-3 text-2xl font-bold">Price history</h2>
              <div className="h-56 rounded-xl border bg-card p-3"><ResponsiveContainer><LineChart data={history}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="date" fontSize={12} /><YAxis fontSize={12} width={70} tickFormatter={(v) => formatPrice(v, p.listing_type)} /><Tooltip formatter={(v: number) => formatPrice(v, p.listing_type)} /><Line type="monotone" dataKey="price" stroke="hsl(170 62% 17%)" strokeWidth={2} dot /></LineChart></ResponsiveContainer></div>
            </section>
          )}
        </div>
        <aside className="lg:sticky lg:top-24 lg:self-start"><EnquiryCard property={p} /></aside>
      </div>
      <Similar property={p} />
    </div>
  );
}
