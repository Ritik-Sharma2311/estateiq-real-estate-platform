import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Heart, MessageSquare } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { PropertyCard } from "@/components/PropertyCard";
import { CardGridSkeleton, EmptyState, ErrorState, ListSkeleton } from "@/components/States";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input, Select, Textarea } from "@/components/ui/input";
import { FieldError, Label } from "@/components/ui/label";
import { useDocumentTitle, useFavoriteToggle, useFavorites } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { appointmentSchema, profileSchema, type ProfileValues } from "@/lib/schemas";
import { useAuth } from "@/stores/auth";
import type { AppNotification, AppointmentWithEnquiry, Enquiry, EnquiryDetail, NotificationPage, NotificationPrefs, Page, PropertyPage, User } from "@/types";

export function Overview() {
  useDocumentTitle("Dashboard");
  const user = useAuth((s) => s.user)!;
  const favorites = useFavorites();
  const enquiries = useQuery({ queryKey: ["enquiries", "overview"], queryFn: () => api<Page<Enquiry>>("/api/v1/enquiries", { params: { page_size: 5 } }) });
  const appointments = useQuery({ queryKey: ["appointments"], queryFn: () => api<AppointmentWithEnquiry[]>("/api/v1/appointments") });
  const notifications = useQuery({ queryKey: ["notifications", "overview"], queryFn: () => api<NotificationPage>("/api/v1/notifications", { params: { page_size: 3 } }) });
  const upcoming = (appointments.data ?? []).filter((a) => a.status !== "CANCELLED" && new Date(a.scheduled_at) > new Date());
  const cards = [
    { label: "Saved homes", value: favorites.data?.length ?? 0, icon: Heart, to: "/dashboard/favorites" },
    { label: "Enquiries", value: enquiries.data?.total ?? 0, icon: MessageSquare, to: "/dashboard/enquiries" },
    { label: "Upcoming viewings", value: upcoming.length, icon: CalendarClock, to: "/dashboard/appointments" },
  ];
  return (
    <div className="space-y-8">
      <div><h1 className="text-3xl font-bold">Welcome back, {user.full_name.split(" ")[0]}</h1><p className="text-muted-foreground">Here&apos;s where your home search stands.</p></div>
      <div className="grid gap-4 sm:grid-cols-3">
        {cards.map(({ label, value, icon: Icon, to }) => (
          <Link key={label} to={to} className="rounded-xl border bg-card p-5 shadow-card transition hover:border-primary">
            <Icon className="mb-3 size-5 text-primary" /><p className="text-3xl font-bold">{value}</p><p className="text-sm text-muted-foreground">{label}</p>
          </Link>
        ))}
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card><CardHeader><CardTitle>Recent enquiries</CardTitle></CardHeader><CardContent>
          {enquiries.isLoading ? <ListSkeleton rows={3} /> : !enquiries.data?.items.length ? <EmptyState title="No enquiries yet" description="Found something you like? Ask the agent a question." action={<Button asChild><Link to="/properties">Browse homes</Link></Button>} /> : (
            <ul className="divide-y">{enquiries.data.items.map((e) => <li key={e.id} className="flex items-center justify-between gap-3 py-3"><div className="min-w-0"><p className="truncate text-sm font-medium">{e.property_title ?? "General enquiry"}</p><p className="text-xs text-muted-foreground">{formatDate(e.created_at)}</p></div><StatusBadge status={e.status} /></li>)}</ul>
          )}
        </CardContent></Card>
        <Card><CardHeader><CardTitle>Latest notifications</CardTitle></CardHeader><CardContent>
          {notifications.isLoading ? <ListSkeleton rows={3} /> : !notifications.data?.items.length ? <p className="text-sm text-muted-foreground">You&apos;re all caught up.</p> : (
            <ul className="divide-y">{notifications.data.items.map((n) => <li key={n.id} className="py-3"><p className="text-sm font-medium">{n.title}</p><p className="text-xs text-muted-foreground">{n.body}</p></li>)}</ul>
          )}
        </CardContent></Card>
      </div>
    </div>
  );
}

export function Favorites() {
  useDocumentTitle("Favourites");
  const { data: favs, isLoading: favLoading } = useFavorites();
  const { isFavorite, toggle } = useFavoriteToggle();
  const ids = (favs ?? []).map((f) => f.property_id);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["favorite-properties", ids],
    queryFn: () => api<PropertyPage>("/api/v1/properties", { params: { ids: ids.join(","), page_size: 60, status: undefined }, auth: false }),
    enabled: ids.length > 0,
  });
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Favourite properties</h1>
      {favLoading || (ids.length > 0 && isLoading) ? <CardGridSkeleton count={3} /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : ids.length === 0 ? (
        <EmptyState icon={<Heart className="size-6" />} title="No saved homes yet" description="Tap the heart on any listing to keep it here." action={<Button asChild><Link to="/properties">Find homes</Link></Button>} />
      ) : (
        <>
          <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">{data?.items.map((p) => <PropertyCard key={p.id} property={p} isFavorite={isFavorite(p.id)} onToggleFavorite={toggle} />)}</div>
          {data && data.items.length < ids.length && <p className="text-sm text-muted-foreground">{ids.length - data.items.length} saved listing(s) are no longer publicly available.</p>}
        </>
      )}
    </div>
  );
}

function ViewingDialog({ enquiry, onClose }: { enquiry: EnquiryDetail | null; onClose: () => void }) {
  const qc = useQueryClient();
  const form = useForm<{ scheduled_at: string; notes?: string }>({ resolver: zodResolver(appointmentSchema), defaultValues: { scheduled_at: "", notes: "" } });
  const mutation = useMutation({
    mutationFn: (v: { scheduled_at: string; notes?: string }) => api(`/api/v1/enquiries/${enquiry!.id}/appointments`, { method: "POST", body: { scheduled_at: new Date(v.scheduled_at).toISOString(), notes: v.notes || null } }),
    onSuccess: () => { toast.success("Viewing requested. The agent will confirm shortly."); qc.invalidateQueries({ queryKey: ["enquiries"] }); qc.invalidateQueries({ queryKey: ["appointments"] }); form.reset(); onClose(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Dialog open={!!enquiry} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader><DialogTitle>Request a viewing</DialogTitle><DialogDescription>{enquiry?.property_title}</DialogDescription></DialogHeader>
        <form onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="space-y-4" noValidate>
          <div><Label htmlFor="v-when">Preferred date and time</Label><Input id="v-when" type="datetime-local" aria-invalid={!!form.formState.errors.scheduled_at} {...form.register("scheduled_at")} /><FieldError message={form.formState.errors.scheduled_at?.message} /></div>
          <div><Label htmlFor="v-notes">Notes (optional)</Label><Textarea id="v-notes" rows={3} {...form.register("notes")} /></div>
          <DialogFooter><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" disabled={mutation.isPending}>{mutation.isPending ? "Requesting…" : "Request viewing"}</Button></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function EnquiryRow({ enquiry, defaultOpen }: { enquiry: Enquiry; defaultOpen: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const [cancelling, setCancelling] = useState(false);
  const [viewing, setViewing] = useState(false);
  const qc = useQueryClient();
  const detail = useQuery({ queryKey: ["enquiry", enquiry.id], queryFn: () => api<EnquiryDetail>(`/api/v1/enquiries/${enquiry.id}`), enabled: open });
  const cancel = useMutation({
    mutationFn: () => api(`/api/v1/enquiries/${enquiry.id}/status`, { method: "PATCH", body: { status: "CANCELLED" } }),
    onSuccess: () => { toast.success("Enquiry cancelled"); setCancelling(false); qc.invalidateQueries({ queryKey: ["enquiries"] }); qc.invalidateQueries({ queryKey: ["enquiry", enquiry.id] }); },
    onError: (e) => { toast.error(errorMessage(e)); setCancelling(false); },
  });
  const isOpen = ["PENDING", "CONTACTED", "SCHEDULED"].includes(enquiry.status);
  return (
    <li className="rounded-xl border bg-card shadow-card" data-testid="enquiry-row">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex w-full items-center gap-4 p-4 text-left">
        <img src={enquiry.property_image_url ?? "/photos/exterior-apartment-1.jpg"} alt="" className="size-16 rounded-lg object-cover" />
        <div className="min-w-0 flex-1"><p className="truncate font-medium">{enquiry.property_title ?? "General enquiry"}</p><p className="text-sm text-muted-foreground">{enquiry.property_locality} · sent {formatDate(enquiry.created_at)}</p></div>
        <StatusBadge status={enquiry.status} />
      </button>
      {open && (
        <div className="space-y-4 border-t p-4">
          <p className="rounded-lg bg-secondary p-3 text-sm">{enquiry.message}</p>
          {detail.isLoading ? <ListSkeleton rows={2} /> : detail.data && (
            <>
              <div><h3 className="mb-2 text-sm font-semibold">Status history</h3>
                <ol className="space-y-2 border-l pl-4">{detail.data.history.map((h, i) => <li key={i} className="relative text-sm"><span className="absolute -left-[21px] top-1.5 size-2.5 rounded-full bg-primary" /><StatusBadge status={h.to_status} /> <span className="ml-2 text-xs text-muted-foreground">{formatDate(h.created_at, true)}{h.note ? ` · ${h.note}` : ""}</span></li>)}</ol>
              </div>
              {detail.data.appointments.length > 0 && <div><h3 className="mb-2 text-sm font-semibold">Viewings</h3><ul className="space-y-1 text-sm">{detail.data.appointments.map((a) => <li key={a.id} className="flex items-center gap-2"><CalendarClock className="size-4" /> {formatDate(a.scheduled_at, true)} <StatusBadge status={a.status} /></li>)}</ul></div>}
            </>
          )}
          <div className="flex flex-wrap gap-2">
            {enquiry.property_id && <Button variant="outline" size="sm" asChild><Link to={`/properties/${enquiry.property_id}`}>View property</Link></Button>}
            {isOpen && detail.data && <Button size="sm" onClick={() => setViewing(true)}><CalendarClock /> Request viewing</Button>}
            {isOpen && <Button size="sm" variant="destructive" onClick={() => setCancelling(true)}>Cancel enquiry</Button>}
          </div>
        </div>
      )}
      <ConfirmDialog open={cancelling} onOpenChange={setCancelling} title="Cancel this enquiry?" description="The agent will be notified. You can send a new enquiry for this property later." confirmLabel="Cancel enquiry" destructive loading={cancel.isPending} onConfirm={() => cancel.mutate()} />
      <ViewingDialog enquiry={viewing ? detail.data ?? null : null} onClose={() => setViewing(false)} />
    </li>
  );
}

export function MyEnquiries() {
  useDocumentTitle("My enquiries");
  const [params] = useSearchParams();
  const [status, setStatus] = useState("");
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["enquiries", status], queryFn: () => api<Page<Enquiry>>("/api/v1/enquiries", { params: { status, page_size: 50 } }) });
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3"><h1 className="text-3xl font-bold">My enquiries</h1>
        <Select aria-label="Filter by status" className="w-44" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All statuses</option>{["PENDING", "CONTACTED", "SCHEDULED", "COMPLETED", "CANCELLED"].map((s) => <option key={s} value={s}>{s[0] + s.slice(1).toLowerCase()}</option>)}</Select>
      </div>
      {isLoading ? <ListSkeleton /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : !data?.items.length ? <EmptyState icon={<MessageSquare className="size-6" />} title="No enquiries here" description="Enquiries you send to agents will appear here with their status." action={<Button asChild><Link to="/properties">Browse homes</Link></Button>} /> : (
        <ul className="space-y-3">{data.items.map((e) => <EnquiryRow key={e.id} enquiry={e} defaultOpen={params.get("open") === e.id} />)}</ul>
      )}
    </div>
  );
}

export function Appointments() {
  useDocumentTitle("Appointments");
  const qc = useQueryClient();
  const [target, setTarget] = useState<AppointmentWithEnquiry | null>(null);
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["appointments"], queryFn: () => api<AppointmentWithEnquiry[]>("/api/v1/appointments") });
  const cancel = useMutation({
    mutationFn: (id: string) => api(`/api/v1/appointments/${id}`, { method: "PATCH", body: { status: "CANCELLED" } }),
    onSuccess: () => { toast.success("Viewing cancelled"); setTarget(null); qc.invalidateQueries({ queryKey: ["appointments"] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Appointments</h1>
      {isLoading ? <ListSkeleton /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : !data?.length ? <EmptyState icon={<CalendarClock className="size-6" />} title="No viewings scheduled" description="Request a viewing from any of your enquiries." action={<Button asChild><Link to="/dashboard/enquiries">Go to enquiries</Link></Button>} /> : (
        <ul className="space-y-3">{data.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4 shadow-card">
            <div><p className="font-medium">{a.property_title}</p><p className="text-sm text-muted-foreground">{a.property_locality} · {formatDate(a.scheduled_at, true)}</p>{a.notes && <p className="mt-1 text-xs">“{a.notes}”</p>}</div>
            <div className="flex items-center gap-3"><StatusBadge status={a.status} />{["REQUESTED", "CONFIRMED"].includes(a.status) && <Button size="sm" variant="outline" onClick={() => setTarget(a)}>Cancel</Button>}</div>
          </li>
        ))}</ul>
      )}
      <ConfirmDialog open={!!target} onOpenChange={(o) => !o && setTarget(null)} title="Cancel this viewing?" description={`Your viewing of ${target?.property_title ?? "this property"} will be cancelled and the agent notified.`} confirmLabel="Cancel viewing" destructive loading={cancel.isPending} onConfirm={() => target && cancel.mutate(target.id)} />
    </div>
  );
}

export function Notifications() {
  useDocumentTitle("Notifications");
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["notifications", "list"], queryFn: () => api<NotificationPage>("/api/v1/notifications", { params: { page_size: 50 } }) });
  const prefs = useQuery({ queryKey: ["notification-prefs"], queryFn: () => api<NotificationPrefs>("/api/v1/notifications/preferences") });
  const refresh = () => qc.invalidateQueries({ queryKey: ["notifications"] });
  const read = useMutation({ mutationFn: (n: AppNotification) => api(`/api/v1/notifications/${n.id}/read`, { method: "POST" }), onSuccess: refresh });
  const readAll = useMutation({ mutationFn: () => api("/api/v1/notifications/read-all", { method: "POST" }), onSuccess: () => { toast.success("All caught up"); refresh(); } });
  const savePrefs = useMutation({
    mutationFn: (patch: Partial<NotificationPrefs>) => api<NotificationPrefs>("/api/v1/notifications/preferences", { method: "PUT", body: patch }),
    onSuccess: (d) => { qc.setQueryData(["notification-prefs"], d); toast.success("Preferences saved"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between"><h1 className="text-3xl font-bold">Notifications</h1><Button variant="outline" size="sm" disabled={!list.data?.unread} onClick={() => readAll.mutate()}>Mark all as read</Button></div>
      <Card><CardContent className="flex flex-wrap gap-6 p-5">
        {([["in_app_enabled", "In-app notifications"], ["email_enabled", "Email notifications"]] as const).map(([key, label]) => (
          <label key={key} className="flex cursor-pointer items-center gap-2 text-sm font-medium">
            <input type="checkbox" className="size-4 accent-[hsl(170,62%,17%)]" checked={prefs.data?.[key] ?? true} disabled={prefs.isLoading || savePrefs.isPending} onChange={(e) => savePrefs.mutate({ [key]: e.target.checked })} /> {label}
          </label>
        ))}
      </CardContent></Card>
      {list.isLoading ? <ListSkeleton /> : list.error ? <ErrorState error={list.error} onRetry={() => list.refetch()} /> : !list.data?.items.length ? <EmptyState title="No notifications yet" description="Updates about your enquiries and viewings will show up here." /> : (
        <ul className="space-y-2">{list.data.items.map((n) => (
          <li key={n.id}><button type="button" onClick={() => !n.is_read && read.mutate(n)} className={`w-full rounded-xl border p-4 text-left shadow-card ${n.is_read ? "bg-card" : "border-primary/40 bg-primary/5"}`}>
            <div className="flex items-center justify-between gap-3"><p className="font-medium">{n.title}</p><span className="text-xs text-muted-foreground">{formatDate(n.created_at, true)}</span></div>
            <p className="mt-1 text-sm text-muted-foreground">{n.body}</p>
            {!n.is_read && <span className="mt-2 inline-block text-xs font-medium text-primary">New</span>}
          </button></li>
        ))}</ul>
      )}
    </div>
  );
}

export function Profile() {
  useDocumentTitle("Profile settings");
  const { user, setUser } = useAuth();
  const form = useForm<ProfileValues>({ resolver: zodResolver(profileSchema), defaultValues: { full_name: user?.full_name ?? "", phone: user?.phone ?? "", city: user?.city ?? "", about: user?.about ?? "" } });
  const mutation = useMutation({
    mutationFn: (v: ProfileValues) => api<User>("/api/v1/users/me", { method: "PATCH", body: { ...v, phone: v.phone || null } }),
    onSuccess: (u) => { setUser(u); toast.success("Profile updated"); form.reset(form.getValues()); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const e = form.formState.errors;
  return (
    <div className="max-w-xl space-y-6">
      <h1 className="text-3xl font-bold">Profile settings</h1>
      <Card><CardContent className="p-6">
        <form onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="space-y-4" noValidate>
          <div><Label htmlFor="p-email">Email</Label><Input id="p-email" value={user?.email ?? ""} disabled readOnly /></div>
          <div><Label htmlFor="p-name">Full name</Label><Input id="p-name" aria-invalid={!!e.full_name} {...form.register("full_name")} /><FieldError message={e.full_name?.message} /></div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div><Label htmlFor="p-phone">Phone</Label><Input id="p-phone" type="tel" aria-invalid={!!e.phone} {...form.register("phone")} /><FieldError message={e.phone?.message} /></div>
            <div><Label htmlFor="p-city">City</Label><Input id="p-city" {...form.register("city")} /></div>
          </div>
          <div><Label htmlFor="p-about">About you</Label><Textarea id="p-about" rows={3} {...form.register("about")} /><FieldError message={e.about?.message} /></div>
          <Button type="submit" disabled={mutation.isPending || !form.formState.isDirty}>{mutation.isPending ? "Saving…" : "Save changes"}</Button>
        </form>
      </CardContent></Card>
    </div>
  );
}
