import { ArrowLeftRight, Bell, Building2, LayoutDashboard, LogOut, Menu, ShieldCheck, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Maya } from "@/components/Maya";
import { useUnreadCount } from "@/hooks/queries";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useAuth } from "@/stores/auth";
import { useCompare } from "@/stores/compare";
import { useServerStatus } from "@/stores/server";

function Logo({ light = false }: { light?: boolean }) {
  return (
    <Link to="/" className="group flex items-center gap-2" aria-label="EstateIQ home">
      <span className="grid size-9 place-items-center rounded-xl bg-gradient-to-br from-accent to-orange-500 text-white shadow-md transition-transform group-hover:rotate-6"><Building2 className="size-5" /></span>
      <span className={cn("font-display text-xl font-bold tracking-tight", light ? "text-white" : "text-primary")}>Estate<span className="text-accent">IQ</span></span>
    </Link>
  );
}

const navClassDark = ({ isActive }: { isActive: boolean }) => cn("rounded-full px-3.5 py-2 text-sm font-medium transition-colors hover:bg-secondary", isActive && "bg-secondary text-primary");
const navClassLight = ({ isActive }: { isActive: boolean }) => cn("rounded-full px-3.5 py-2 text-sm font-medium text-white/90 transition-colors hover:bg-white/15", isActive && "bg-white/15 text-white");

function AccountMenu({ light = false }: { light?: boolean }) {
  const { user, refreshToken, clear } = useAuth();
  const navigate = useNavigate();
  const { data: unread } = useUnreadCount();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, []);

  if (!user) {
    return (
      <div className="hidden items-center gap-2 sm:flex">
        <Button variant="ghost" asChild className={light ? "text-white hover:bg-white/15 hover:text-white" : undefined}><Link to="/login">Sign in</Link></Button>
        <Button asChild><Link to="/register">Get started</Link></Button>
      </div>
    );
  }

  const logout = async () => {
    if (refreshToken) await api("/api/v1/auth/logout", { method: "POST", body: { refresh_token: refreshToken }, auth: false }).catch(() => undefined);
    clear();
    setOpen(false);
    navigate("/");
  };
  const staff = user.role !== "CONSUMER";

  return (
    <div className="flex items-center gap-1" ref={ref}>
      <Button variant="ghost" size="icon" asChild className={cn("relative", light && "text-white hover:bg-white/15 hover:text-white")} aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`}>
        <Link to={staff ? "/admin" : "/dashboard/notifications"}>
          <Bell />
          {!!unread && <span className="absolute -right-0.5 -top-0.5 grid min-w-4 place-items-center rounded-full bg-accent px-1 text-[10px] font-bold text-accent-foreground">{unread}</span>}
        </Link>
      </Button>
      <div className="relative">
        <button type="button" onClick={() => setOpen((o) => !o)} aria-label="Account menu" aria-haspopup="menu" aria-expanded={open} className="flex items-center gap-2 rounded-full border bg-card py-1 pl-1 pr-3 text-sm font-medium hover:bg-secondary">
          <span className="grid size-7 place-items-center rounded-full bg-primary text-xs text-primary-foreground">{user.full_name.charAt(0).toUpperCase()}</span>
          <span className="hidden max-w-[8rem] truncate sm:inline">{user.full_name.split(" ")[0]}</span>
        </button>
        {open && (
          <div role="menu" className="absolute right-0 z-50 mt-2 w-56 rounded-xl border bg-card p-1.5 shadow-xl">
            <p className="px-3 py-2 text-xs text-muted-foreground">{user.email}</p>
            <Link role="menuitem" to="/dashboard" onClick={() => setOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-secondary"><LayoutDashboard className="size-4" /> My dashboard</Link>
            {staff && <Link role="menuitem" to="/admin" onClick={() => setOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-secondary"><ShieldCheck className="size-4" /> {user.role === "ADMIN" ? "Admin console" : "Agent console"}</Link>}
            <button role="menuitem" type="button" onClick={logout} className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm hover:bg-secondary"><LogOut className="size-4" /> Sign out</button>
          </div>
        )}
      </div>
    </div>
  );
}

function Header() {
  const location = useLocation();
  // The menu is open only for the page it was opened on, so navigating closes it.
  const [openOn, setMobileOn] = useState<string | null>(null);
  const mobile = openOn === location.pathname;
  const setMobile = (open: boolean) => setMobileOn(open ? location.pathname : null);
  const compareCount = useCompare((s) => s.ids.length);
  const user = useAuth((s) => s.user);
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 24);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  const overHero = location.pathname === "/" && !scrolled && !mobile;
  const navClass = overHero ? navClassLight : navClassDark;
  const links = (
    <>
      <NavLink to="/properties?listing_type=SALE" className={navClass}>Buy</NavLink>
      <NavLink to="/properties?listing_type=RENT" className={navClass}>Rent</NavLink>
      <NavLink to="/compare" className={navClass}>Compare{compareCount > 0 && <span className="ml-1.5 rounded-full bg-accent px-1.5 text-xs font-bold text-accent-foreground">{compareCount}</span>}</NavLink>
      <NavLink to="/help" className={navClass}>Help</NavLink>
      <NavLink to="/about" className={navClass}>About</NavLink>
      <NavLink to="/contact" className={navClass}>Contact</NavLink>
    </>
  );
  return (
    <header className={cn("sticky top-0 z-40 transition-all duration-300", location.pathname === "/" && "-mb-16", overHero ? "border-b border-transparent bg-transparent" : "border-b bg-background/85 shadow-sm backdrop-blur-xl")}>
      <div className="container flex h-16 items-center justify-between gap-4">
        <div className="flex items-center gap-6">
          <Logo light={overHero} />
          <nav aria-label="Main" className="hidden items-center gap-1 lg:flex">{links}</nav>
        </div>
        <div className="flex items-center gap-2">
          <AccountMenu light={overHero} />
          <Button variant="ghost" size="icon" className={cn("lg:hidden", overHero && "text-white hover:bg-white/15 hover:text-white")} onClick={() => setMobile(!mobile)} aria-label={mobile ? "Close menu" : "Open menu"} aria-expanded={mobile}>
            {mobile ? <X /> : <Menu />}
          </Button>
        </div>
      </div>
      {mobile && (
        <nav aria-label="Mobile" className="container flex flex-col gap-1 border-t py-3 lg:hidden">
          {links}
          {!user && (
            <div className="mt-2 grid grid-cols-2 gap-2 border-t pt-3 sm:hidden">
              <Button variant="outline" asChild><Link to="/login">Sign in</Link></Button>
              <Button asChild><Link to="/register">Get started</Link></Button>
            </div>
          )}
        </nav>
      )}
    </header>
  );
}

function Footer() {
  return (
    <footer className="mt-24 bg-primary text-primary-foreground">
      <div className="container grid gap-10 py-14 md:grid-cols-12">
        <div className="space-y-4 md:col-span-5">
          <Logo light />
          <p className="max-w-sm text-sm leading-relaxed text-primary-foreground/70">Discover, compare and enquire about homes across Delhi NCR — by search, by map, or by talking to Maya, our AI sales assistant. All listings in this demonstration are fictional sample data.</p>
          <button type="button" onClick={() => window.dispatchEvent(new Event("open-maya"))} className="inline-flex items-center gap-2 rounded-full bg-white/10 px-4 py-2 text-sm font-medium transition hover:bg-white/20">Ask Maya anything →</button>
        </div>
        <nav aria-label="Explore" className="space-y-2.5 text-sm md:col-span-2">
          <p className="font-semibold">Explore</p>
          <Link className="block text-primary-foreground/70 transition hover:text-white" to="/properties?listing_type=SALE">Homes for sale</Link>
          <Link className="block text-primary-foreground/70 transition hover:text-white" to="/properties?listing_type=RENT">Homes for rent</Link>
          <Link className="block text-primary-foreground/70 transition hover:text-white" to="/compare">Compare properties</Link>
        </nav>
        <nav aria-label="Popular searches" className="space-y-2.5 text-sm md:col-span-3">
          <p className="font-semibold">Popular searches</p>
          <Link className="block text-primary-foreground/70 transition hover:text-white" to="/properties?locality=gurugram&bedrooms=3">3 BHK in Gurugram</Link>
          <Link className="block text-primary-foreground/70 transition hover:text-white" to="/properties?locality=dwarka&listing_type=RENT">Rentals in Dwarka</Link>
          <Link className="block text-primary-foreground/70 transition hover:text-white" to="/properties?property_type=VILLA">Villas</Link>
        </nav>
        <nav aria-label="Company" className="space-y-2.5 text-sm md:col-span-2">
          <p className="font-semibold">Company</p>
          <Link className="block text-primary-foreground/70 transition hover:text-white" to="/about">About EstateIQ</Link>
          <Link className="block text-primary-foreground/70 transition hover:text-white" to="/help">Help centre</Link>
          <Link className="block text-primary-foreground/70 transition hover:text-white" to="/contact">Contact us</Link>
        </nav>
      </div>
      <div className="border-t border-white/10 py-5 text-center text-xs text-primary-foreground/55">© {new Date().getFullYear()} EstateIQ · Demonstration project · Sample data only</div>
    </footer>
  );
}

function CompareTray() {
  const ids = useCompare((s) => s.ids);
  const clear = useCompare((s) => s.clear);
  const { pathname } = useLocation();
  if (ids.length === 0 || pathname === "/compare") return null;
  return (
    <div className="fixed inset-x-0 bottom-4 z-40 flex justify-center px-4">
      <div className="flex items-center gap-3 rounded-full border bg-card px-4 py-2 shadow-xl">
        <ArrowLeftRight className="size-4 text-primary" aria-hidden="true" />
        <span className="text-sm font-medium">{ids.length} selected to compare</span>
        <Button size="sm" asChild disabled={ids.length < 2}><Link to="/compare">Compare</Link></Button>
        <Button size="sm" variant="ghost" onClick={clear}>Clear</Button>
      </div>
    </div>
  );
}

function WakingBanner() {
  const waking = useServerStatus((s) => s.waking);
  if (!waking) return null;
  return (
    <div role="status" data-testid="waking-banner" className="fixed inset-x-0 top-0 z-[60] flex items-center justify-center gap-3 bg-gold px-4 py-2 text-center text-sm font-medium text-amber-950 shadow-md">
      <span className="size-2.5 shrink-0 animate-ping rounded-full bg-amber-900" aria-hidden="true" />
      Waking up the demo server (free hosting sleeps when idle) — your results will appear automatically, usually within a minute.
    </div>
  );
}

export function Layout() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="skip-link">Skip to content</a>
      <WakingBanner />
      <Header />
      <main id="main" className="flex-1">
        <Outlet />
      </main>
      <Footer />
      <Maya />
      <CompareTray />
    </div>
  );
}
