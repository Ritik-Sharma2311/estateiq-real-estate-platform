import { Bot, Building2, KanbanSquare, LayoutDashboard, MessageSquare, Users } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { cn } from "@/lib/utils";
import { useAuth } from "@/stores/auth";

export function AdminLayout() {
  const user = useAuth((s) => s.user)!;
  const items = [
    { to: "/admin", label: "Overview", icon: LayoutDashboard, end: true },
    { to: "/admin/properties", label: "Properties", icon: Building2 },
    { to: "/admin/listing-status", label: "Listing status", icon: KanbanSquare },
    { to: "/admin/enquiries", label: "Enquiries", icon: MessageSquare },
    { to: "/admin/maya", label: "Maya (AI calls)", icon: Bot },
    ...(user.role === "ADMIN" ? [{ to: "/admin/users", label: "Users", icon: Users }] : []),
  ];
  return (
    <div className="container grid grid-cols-[minmax(0,1fr)] gap-6 py-6 lg:grid-cols-[220px_minmax(0,1fr)] lg:gap-8 lg:py-8">
      <aside className="min-w-0">
        <p className="mb-1 hidden text-lg font-semibold lg:block">{user.role === "ADMIN" ? "Admin console" : "Agent console"}</p>
        <p className="mb-4 hidden text-xs text-muted-foreground lg:block">{user.email}</p>
        <nav aria-label="Console" className="flex gap-1 overflow-x-auto lg:flex-col">
          {items.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => cn("flex items-center gap-2.5 whitespace-nowrap rounded-lg px-3 py-2.5 text-sm font-medium hover:bg-secondary", isActive && "bg-primary text-primary-foreground hover:bg-primary")}>
              <Icon className="size-4" /> {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="min-w-0"><Outlet /></div>
    </div>
  );
}
