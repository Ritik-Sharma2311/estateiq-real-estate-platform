import { Bell, CalendarDays, Heart, LayoutDashboard, MessageSquare, UserCog } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { useUnreadCount } from "@/hooks/queries";
import { cn } from "@/lib/utils";
import { useAuth } from "@/stores/auth";

const items = [
  { to: "/dashboard", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/dashboard/favorites", label: "Favourites", icon: Heart },
  { to: "/dashboard/enquiries", label: "My enquiries", icon: MessageSquare },
  { to: "/dashboard/appointments", label: "Appointments", icon: CalendarDays },
  { to: "/dashboard/notifications", label: "Notifications", icon: Bell },
  { to: "/dashboard/profile", label: "Profile settings", icon: UserCog },
];

export function DashboardLayout() {
  const user = useAuth((s) => s.user);
  const { data: unread } = useUnreadCount();
  return (
    <div className="container grid gap-8 py-8 lg:grid-cols-[240px_1fr]">
      <aside>
        <p className="mb-4 hidden font-serif text-lg font-semibold lg:block">Hi, {user?.full_name.split(" ")[0]}</p>
        <nav aria-label="Dashboard" className="flex gap-1 overflow-x-auto lg:flex-col">
          {items.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => cn("flex items-center gap-2.5 whitespace-nowrap rounded-lg px-3 py-2.5 text-sm font-medium hover:bg-secondary", isActive && "bg-primary text-primary-foreground hover:bg-primary")}>
              <Icon className="size-4" /> {label}
              {label === "Notifications" && !!unread && <span className="ml-auto rounded-full bg-accent px-1.5 text-xs font-bold text-accent-foreground">{unread}</span>}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="min-w-0"><Outlet /></div>
    </div>
  );
}
