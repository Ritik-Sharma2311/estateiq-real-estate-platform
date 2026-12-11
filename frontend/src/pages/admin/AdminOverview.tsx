import { useQuery } from "@tanstack/react-query";
import { Activity, Building2, MessageSquare, Users } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ErrorState, ListSkeleton } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useDocumentTitle } from "@/hooks/queries";
import { api } from "@/lib/api";
import { formatPrice, titleCase } from "@/lib/format";
import { useAuth } from "@/stores/auth";
import type { EnquiryStats, LlmUsage, PropertyStats, UserStats } from "@/types";

const TEAL = "#0f4c43";
const AMBER = "#d9890b";

function Kpi({ icon: Icon, label, value, hint }: { icon: typeof Users; label: string; value: string | number; hint?: string }) {
  return (
    <Card><CardContent className="p-5 pt-5">
      <Icon className="mb-3 size-5 text-primary" /><p className="text-3xl font-bold">{value}</p><p className="text-sm text-muted-foreground">{label}</p>{hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
    </CardContent></Card>
  );
}

function SmartSearchUsage() {
  const { data, isLoading, error } = useQuery({ queryKey: ["admin", "llm-usage"], queryFn: () => api<LlmUsage>("/api/v1/properties/admin/smart-search-usage") });
  if (isLoading) return <ListSkeleton rows={2} />;
  if (error || !data) return <ErrorState error={error} />;
  const modelShare = data.total_requests ? Math.round((data.model_requests / data.total_requests) * 100) : 0;
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between space-y-0">
        <div><CardTitle>Smart Search usage</CardTitle><p className="text-sm text-muted-foreground">Smart Search, Ask a listing, price check and enquiry copilot (all AI features, each with a no-model fallback)</p></div>
        <div className="flex items-center gap-2"><Badge variant="outline">{data.model}</Badge><Badge variant={data.configured ? "success" : "warning"}>{data.configured ? "Model connected" : "Fallback parser (no key)"}</Badge></div>
      </CardHeader>
      <CardContent className="space-y-5">
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4" data-testid="llm-usage">
          {[["Requests", data.total_requests], ["Model answers", `${data.model_requests} (${modelShare}%)`], ["Tokens used", data.total_tokens.toLocaleString("en-IN")], ["Avg latency", `${data.avg_latency_ms} ms`]].map(([l, v]) => (
            <div key={l as string}><dt className="text-xs text-muted-foreground">{l}</dt><dd className="text-2xl font-bold">{v}</dd></div>
          ))}
        </dl>
        <p className="text-xs text-muted-foreground">Prompt tokens {data.prompt_tokens.toLocaleString("en-IN")} · completion tokens {data.completion_tokens.toLocaleString("en-IN")} · fallback answers {data.fallback_requests}</p>
        {data.daily.length > 0 && (
          <div className="h-44" role="img" aria-label="Daily Smart Search requests and tokens">
            <ResponsiveContainer><BarChart data={data.daily}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="day" fontSize={11} tickFormatter={(d: string) => d.slice(5)} /><YAxis fontSize={11} allowDecimals={false} width={32} /><Tooltip /><Bar dataKey="requests" name="Requests" fill={TEAL} radius={[4, 4, 0, 0]} /><Bar dataKey="tokens" name="Tokens" fill={AMBER} radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export default function AdminOverview() {
  useDocumentTitle("Console overview");
  const user = useAuth((s) => s.user)!;
  const props = useQuery({ queryKey: ["admin", "property-stats"], queryFn: () => api<PropertyStats>("/api/v1/properties/admin/stats") });
  const enq = useQuery({ queryKey: ["admin", "enquiry-stats"], queryFn: () => api<EnquiryStats>("/api/v1/enquiries/stats") });
  const users = useQuery({ queryKey: ["admin", "user-stats"], queryFn: () => api<UserStats>("/api/v1/admin/users/stats"), enabled: user.role === "ADMIN" });
  if (props.error) return <ErrorState error={props.error} onRetry={() => props.refetch()} />;
  const active = props.data?.by_status.find((s) => s.status === "ACTIVE")?.count ?? 0;
  const pending = enq.data?.by_status.find((s) => s.status === "PENDING")?.count ?? 0;

  return (
    <div className="space-y-8">
      <div><h1 className="text-3xl font-bold">Overview</h1><p className="text-muted-foreground">{user.role === "ADMIN" ? "Platform-wide activity" : "Your listings and enquiries"}</p></div>
      {props.isLoading ? <ListSkeleton rows={2} /> : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Kpi icon={Building2} label="Total listings" value={props.data?.total ?? 0} hint={`${active} active`} />
          <Kpi icon={MessageSquare} label="Enquiries" value={enq.data?.total ?? 0} hint={`${pending} awaiting response`} />
          {user.role === "ADMIN" && <Kpi icon={Users} label="Registered users" value={users.data?.total ?? 0} hint={`${users.data?.agents ?? 0} agents`} />}
          <Kpi icon={Activity} label="Avg. sale price" value={props.data?.avg_sale_price ? formatPrice(props.data.avg_sale_price) : "—"} hint={props.data?.avg_monthly_rent ? `Avg. rent ${formatPrice(props.data.avg_monthly_rent, "RENT")}` : undefined} />
        </div>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card><CardHeader><CardTitle>Listings by status</CardTitle></CardHeader><CardContent className="h-64">
          <ResponsiveContainer><BarChart data={props.data?.by_status.map((s) => ({ ...s, label: titleCase(s.status) }))}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="label" fontSize={11} /><YAxis allowDecimals={false} fontSize={11} width={32} /><Tooltip /><Bar dataKey="count" name="Listings" fill={TEAL} radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer>
        </CardContent></Card>
        <Card><CardHeader><CardTitle>Enquiries, last 14 days</CardTitle></CardHeader><CardContent className="h-64">
          {enq.data?.daily.length ? <ResponsiveContainer><LineChart data={enq.data.daily}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="day" fontSize={11} tickFormatter={(d: string) => d.slice(5)} /><YAxis allowDecimals={false} fontSize={11} width={32} /><Tooltip /><Line type="monotone" dataKey="count" name="Enquiries" stroke={AMBER} strokeWidth={2} dot /></LineChart></ResponsiveContainer> : <p className="grid h-full place-items-center text-sm text-muted-foreground">No enquiries in this period.</p>}
        </CardContent></Card>
        <Card className="lg:col-span-2"><CardHeader><CardTitle>Top localities (active listings)</CardTitle></CardHeader><CardContent className="h-56">
          <ResponsiveContainer><BarChart data={props.data?.top_localities} layout="vertical" margin={{ left: 40 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" allowDecimals={false} fontSize={11} /><YAxis dataKey="status" type="category" fontSize={11} width={100} /><Tooltip /><Bar dataKey="count" name="Listings" fill={TEAL} radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer>
        </CardContent></Card>
      </div>
      {user.role === "ADMIN" && <SmartSearchUsage />}
    </div>
  );
}
