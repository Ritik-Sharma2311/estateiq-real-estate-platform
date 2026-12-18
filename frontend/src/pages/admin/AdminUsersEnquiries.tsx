import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { CopilotTrigger, EnquiryCopilotDialog } from "@/components/EnquiryCopilot";
import { Pagination } from "@/components/Pagination";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/States";
import { StatusBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input, Select } from "@/components/ui/input";
import { FieldError, Label } from "@/components/ui/label";
import { useDocumentTitle } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { formatDate, titleCase } from "@/lib/format";
import { registerSchema } from "@/lib/schemas";
import { useAuth } from "@/stores/auth";
import type { Enquiry, EnquiryStatus, Page, User } from "@/types";

const createSchema = registerSchema.pick({ full_name: true, email: true, password: true }).extend({ role: z.enum(["AGENT", "ADMIN", "CONSUMER"]) });
type CreateValues = z.infer<typeof createSchema>;

function CreateUserDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const form = useForm<CreateValues>({ resolver: zodResolver(createSchema), defaultValues: { full_name: "", email: "", password: "", role: "AGENT" } });
  const m = useMutation({
    mutationFn: (v: CreateValues) => api<User>("/api/v1/admin/users", { method: "POST", body: v }),
    onSuccess: () => { toast.success("Account created"); qc.invalidateQueries({ queryKey: ["admin-users"] }); form.reset(); onClose(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const e = form.formState.errors;
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader><DialogTitle>Create account</DialogTitle><DialogDescription>Agents can publish listings and respond to enquiries.</DialogDescription></DialogHeader>
        <form onSubmit={form.handleSubmit((v) => m.mutate(v))} className="space-y-4" noValidate>
          <div><Label htmlFor="u-name">Full name</Label><Input id="u-name" {...form.register("full_name")} /><FieldError message={e.full_name?.message} /></div>
          <div><Label htmlFor="u-email">Email</Label><Input id="u-email" type="email" {...form.register("email")} /><FieldError message={e.email?.message} /></div>
          <div><Label htmlFor="u-pass">Temporary password</Label><Input id="u-pass" type="password" autoComplete="new-password" {...form.register("password")} /><FieldError message={e.password?.message} /></div>
          <div><Label htmlFor="u-role">Role</Label><Select id="u-role" {...form.register("role")}><option value="AGENT">Agent</option><option value="CONSUMER">Consumer</option><option value="ADMIN">Admin</option></Select></div>
          <DialogFooter><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" disabled={m.isPending}>Create</Button></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function AdminUsers() {
  useDocumentTitle("Users");
  const me = useAuth((s) => s.user)!;
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [toggling, setToggling] = useState<User | null>(null);
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["admin-users", q, role, page], queryFn: () => api<Page<User>>("/api/v1/admin/users", { params: { q, role, page, page_size: 10 } }), placeholderData: (p) => p });
  const update = useMutation({
    mutationFn: ({ id, ...body }: { id: string; role?: string; is_active?: boolean }) => api(`/api/v1/admin/users/${id}`, { method: "PATCH", body }),
    onSuccess: () => { toast.success("User updated"); setToggling(null); qc.invalidateQueries({ queryKey: ["admin-users"] }); qc.invalidateQueries({ queryKey: ["admin", "user-stats"] }); },
    onError: (e) => { toast.error(errorMessage(e)); setToggling(null); },
  });
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3"><h1 className="text-3xl font-bold">Users</h1><Button onClick={() => setCreating(true)}><UserPlus /> New account</Button></div>
      <div className="flex flex-wrap gap-3">
        <Input aria-label="Search users" placeholder="Search name or email…" className="max-w-xs" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select aria-label="Filter by role" className="w-40" value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }}><option value="">All roles</option><option value="CONSUMER">Consumers</option><option value="AGENT">Agents</option><option value="ADMIN">Admins</option></Select>
      </div>
      {isLoading ? <ListSkeleton rows={6} /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : !data?.items.length ? <EmptyState title="No users match" /> : (
        <div className="relative overflow-x-auto rounded-xl border bg-card shadow-card">
          <table className="w-full min-w-[680px] text-sm"><caption className="sr-only">User accounts</caption>
            <thead className="bg-secondary/60 text-left text-xs uppercase text-muted-foreground"><tr><th scope="col" className="p-3">User</th><th scope="col" className="p-3">Role</th><th scope="col" className="p-3">Joined</th><th scope="col" className="p-3">Status</th><th scope="col" className="p-3 text-right">Actions</th></tr></thead>
            <tbody>{data.items.map((u) => (
              <tr key={u.id} className="border-t"><td className="p-3"><p className="font-medium">{u.full_name}</p><p className="text-xs text-muted-foreground">{u.email}</p></td>
                <td className="p-3"><Select aria-label={`Role for ${u.email}`} className="h-8 w-32 text-xs" value={u.role} disabled={u.id === me.id || update.isPending} onChange={(e) => update.mutate({ id: u.id, role: e.target.value })}><option value="CONSUMER">Consumer</option><option value="AGENT">Agent</option><option value="ADMIN">Admin</option></Select></td>
                <td className="p-3 text-muted-foreground">{formatDate(u.created_at)}</td>
                <td className="p-3"><Badge variant={u.is_active ? "success" : "danger"}>{u.is_active ? "Active" : "Disabled"}</Badge></td>
                <td className="p-3 text-right"><Button size="sm" variant="outline" disabled={u.id === me.id} onClick={() => setToggling(u)}>{u.is_active ? "Disable" : "Enable"}</Button></td></tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Pagination page={page} totalPages={data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1} onChange={setPage} />
      <CreateUserDialog open={creating} onClose={() => setCreating(false)} />
      <ConfirmDialog open={!!toggling} onOpenChange={(o) => !o && setToggling(null)} title={toggling?.is_active ? "Disable this account?" : "Enable this account?"} description={toggling?.is_active ? `${toggling.email} will be signed out everywhere and unable to sign in.` : `${toggling?.email} will be able to sign in again.`} confirmLabel={toggling?.is_active ? "Disable" : "Enable"} destructive={toggling?.is_active} loading={update.isPending} onConfirm={() => toggling && update.mutate({ id: toggling.id, is_active: !toggling.is_active })} />
    </div>
  );
}

const NEXT: Record<EnquiryStatus, EnquiryStatus[]> = { PENDING: ["CONTACTED", "SCHEDULED", "CANCELLED"], CONTACTED: ["SCHEDULED", "COMPLETED", "CANCELLED"], SCHEDULED: ["COMPLETED", "CANCELLED"], COMPLETED: [], CANCELLED: [] };

export function AdminEnquiries() {
  useDocumentTitle("Enquiries");
  const qc = useQueryClient();
  const [status, setStatus] = useState("");
  const [kind, setKind] = useState("");
  const [page, setPage] = useState(1);
  const [assist, setAssist] = useState<Enquiry | null>(null);
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["admin-enquiries", status, kind, page], queryFn: () => api<Page<Enquiry>>("/api/v1/enquiries", { params: { status, kind, page, page_size: 10 } }), placeholderData: (p) => p });
  const update = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => api(`/api/v1/enquiries/${id}/status`, { method: "PATCH", body: { status } }),
    onSuccess: () => { toast.success("Enquiry updated. The customer has been notified."); qc.invalidateQueries({ queryKey: ["admin-enquiries"] }); qc.invalidateQueries({ queryKey: ["admin", "enquiry-stats"] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Enquiries</h1>
      <div className="flex flex-wrap gap-3">
        <Select aria-label="Filter by status" className="w-44" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option>{Object.keys(NEXT).map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select>
        <Select aria-label="Filter by type" className="w-44" value={kind} onChange={(e) => { setKind(e.target.value); setPage(1); }}><option value="">All types</option><option value="PROPERTY">Property enquiries</option><option value="GENERAL">Contact form</option></Select>
      </div>
      {isLoading ? <ListSkeleton rows={6} /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : !data?.items.length ? <EmptyState title="No enquiries found" description="New enquiries will appear here as consumers get in touch." /> : (
        <div className="relative overflow-x-auto rounded-xl border bg-card shadow-card">
          <table className="w-full min-w-[760px] text-sm"><caption className="sr-only">Enquiries</caption>
            <thead className="bg-secondary/60 text-left text-xs uppercase text-muted-foreground"><tr><th scope="col" className="p-3">From</th><th scope="col" className="p-3">About</th><th scope="col" className="p-3">Received</th><th scope="col" className="p-3">Status</th><th scope="col" className="p-3">Update</th><th scope="col" className="p-3"><span className="sr-only">AI assist</span></th></tr></thead>
            <tbody>{data.items.map((e) => (
              <tr key={e.id} className="border-t align-top" data-testid="enquiry-admin-row"><td className="p-3"><p className="font-medium">{e.contact_name}</p><p className="text-xs text-muted-foreground">{e.contact_email ?? e.contact_phone}</p>{e.source !== "WEB" || !e.consumer_id ? <p className="mt-1 text-[11px] font-medium uppercase text-accent" data-testid="enquiry-source">via {e.source.toLowerCase()}{e.budget ? ` · ${e.budget}` : ""}</p> : null}</td>
                <td className="max-w-xs p-3"><p className="font-medium">{e.property_title ?? "General enquiry"}</p><p className="line-clamp-2 text-xs text-muted-foreground">{e.message}</p></td>
                <td className="p-3 text-muted-foreground">{formatDate(e.created_at)}</td><td className="p-3"><StatusBadge status={e.status} /></td>
                <td className="p-3">{NEXT[e.status].length ? <Select aria-label={`Update status for ${e.contact_name}`} className="h-8 w-36 text-xs" value="" disabled={update.isPending} onChange={(ev) => ev.target.value && update.mutate({ id: e.id, status: ev.target.value })}><option value="">Move to…</option>{NEXT[e.status].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select> : <span className="text-xs text-muted-foreground">Closed</span>}</td>
                <td className="p-3"><CopilotTrigger onClick={() => setAssist(e)} /></td></tr>
            ))}</tbody>
          </table>
        </div>
      )}
      {assist && <EnquiryCopilotDialog key={assist.id} enquiry={assist} onClose={() => setAssist(null)} />}
      <Pagination page={page} totalPages={data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1} onChange={setPage} />
    </div>
  );
}
