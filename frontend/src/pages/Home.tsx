import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Bot, Building2, CalendarCheck, Mic, Search, ShieldCheck, Sparkles, Tag } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { PropertyCard } from "@/components/PropertyCard";
import { SmartSearchBar, useSmartSearch } from "@/components/SmartSearchBar";
import { CardGridSkeleton, ErrorState } from "@/components/States";
import { useDocumentTitle, useFavoriteToggle, useLocalities } from "@/hooks/queries";
import { api } from "@/lib/api";
import { photo } from "@/lib/photo";
import { cn } from "@/lib/utils";
import type { PropertyPage } from "@/types";

function useCount(params: Record<string, string>) {
  return useQuery({
    queryKey: ["count", params],
    queryFn: () => api<PropertyPage>("/api/v1/properties", { params: { ...params, page_size: 1 }, auth: false }),
    select: (d) => d.total,
    staleTime: 300_000,
  });
}

function SectionHead({ eyebrow, title, link, linkLabel = "View all" }: { eyebrow: string; title: string; link?: string; linkLabel?: string }) {
  return (
    <div className="mb-8 flex items-end justify-between gap-4">
      <div>
        <p className="mb-1.5 text-xs font-bold uppercase tracking-[0.18em] text-accent">{eyebrow}</p>
        <h2 className="text-3xl font-bold leading-tight text-balance md:text-4xl">{title}</h2>
      </div>
      {link && (
        <Link to={link} className="group hidden shrink-0 items-center gap-1.5 rounded-full border bg-card px-4 py-2 text-sm font-semibold shadow-sm transition hover:border-primary/30 hover:shadow-md sm:flex">
          {linkLabel} <ArrowRight className="size-4 transition group-hover:translate-x-0.5" />
        </Link>
      )}
    </div>
  );
}

function Featured({ listing, eyebrow, title, link }: { listing: "SALE" | "RENT"; eyebrow: string; title: string; link: string }) {
  const { isFavorite, toggle } = useFavoriteToggle();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["featured", listing],
    queryFn: () => api<PropertyPage>("/api/v1/properties", { params: { listing_type: listing, page_size: 3, sort: "newest" }, auth: false }),
  });
  return (
    <section className="container py-12 md:py-16" aria-labelledby={`featured-${listing}`}>
      <SectionHead eyebrow={eyebrow} title={title} link={link} />
      <h2 id={`featured-${listing}`} className="sr-only">{title}</h2>
      {isLoading ? <CardGridSkeleton count={3} /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : (
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {data?.items.map((p) => <PropertyCard key={p.id} property={p} isFavorite={isFavorite(p.id)} onToggleFavorite={toggle} />)}
        </div>
      )}
    </section>
  );
}

const TYPES = [
  ["Apartments", "APARTMENT", "/photos/exterior-highrise-2.jpg", "md:col-span-2 md:row-span-2"],
  ["Villas", "VILLA", "/photos/exterior-villa-2.jpg", ""],
  ["Independent houses", "INDEPENDENT_HOUSE", "/photos/exterior-house-1.jpg", ""],
  ["Builder floors", "BUILDER_FLOOR", "/photos/exterior-house-2.jpg", ""],
  ["Studios", "STUDIO", "/photos/interior-living-3.jpg", ""],
] as const;

function TypeTile({ label, type, img, cls }: { label: string; type: string; img: string; cls: string }) {
  const { data } = useCount({ property_type: type });
  return (
    <Link to={`/properties?property_type=${type}`} className={cn("group relative block min-h-[170px] overflow-hidden rounded-2xl bg-muted shadow-card", cls)}>
      <img {...photo(img, "(min-width: 768px) 33vw, 50vw")} alt="" loading="lazy" className="absolute inset-0 size-full object-cover transition-transform duration-700 group-hover:scale-110" />
      <span className="absolute inset-0 bg-gradient-to-t from-black/75 via-black/20 to-transparent" />
      <span className="absolute inset-x-0 bottom-0 flex items-end justify-between p-5 text-white">
        <span><span className="block font-display text-xl font-semibold md:text-2xl">{label}</span>{data != null && <span className="text-sm text-white/80">{data} homes</span>}</span>
        <span className="grid size-9 place-items-center rounded-full bg-white/20 backdrop-blur transition group-hover:bg-accent"><ArrowRight className="size-4" /></span>
      </span>
    </Link>
  );
}

const LOCALITY_PHOTOS = ["exterior-highrise-1", "exterior-villa-3", "exterior-apartment-2", "neighbourhood-1", "exterior-house-4", "exterior-highrise-3", "exterior-villa-5", "exterior-apartment-4", "exterior-house-6"];

export default function Home() {
  useDocumentTitle("Find your next home in Delhi NCR");
  const { data: localities } = useLocalities();
  const smart = useSmartSearch();
  const [tab, setTab] = useState<"" | "SALE" | "RENT">("");
  const total = useCount({});
  const rentals = useCount({ listing_type: "RENT" });

  const quick = [["2 BHK for rent in Dwarka", "2 BHK for rent in Dwarka"], ["Villa in Gurugram", "villa in Gurugram"], ["Under 50 lakh in Noida", "buy under 50 lakh in Noida"], ["3 BHK in Faridabad", "3 bhk in Faridabad"]];

  return (
    <>
      {/* ---------- hero ---------- */}
      <section className="relative isolate overflow-hidden bg-primary pb-28 pt-32 text-white md:pb-36 md:pt-40">
        <img {...photo("/photos/hero.jpg", "100vw")} alt="" aria-hidden="true" fetchPriority="high" className="absolute inset-0 -z-20 size-full scale-105 object-cover" />
        <div className="absolute inset-0 -z-10 bg-gradient-to-br from-primary/95 via-primary/75 to-primary/30" />
        <div className="bg-grain absolute inset-0 -z-10" />
        <div className="container grid items-center gap-10 lg:grid-cols-[1.25fr_1fr]">
          <div className="reveal">
            <p className="mb-5 inline-flex items-center gap-2 rounded-full glass px-3.5 py-1.5 text-xs font-semibold tracking-wide"><Sparkles className="size-3.5 text-gold" /> AI-assisted home search for Delhi NCR</p>
            <h1 className="max-w-3xl text-5xl font-bold leading-[1.02] tracking-tight text-balance md:text-7xl">Find the home that <em className="font-display not-italic text-gold">feels</em> like yours.</h1>
            <p className="mt-6 max-w-xl text-lg text-white/80">Search in plain English, browse on the map, or just talk to Maya — she knows every listing and never needs you to sign in.</p>

            <div className="mt-9 max-w-2xl rounded-2xl bg-white p-3 text-foreground shadow-2xl ring-1 ring-black/5">
              <div role="tablist" aria-label="Search for" className="mb-3 flex gap-1 rounded-xl bg-secondary p-1 text-sm font-semibold">
                {[["", "All homes"], ["SALE", "Buy"], ["RENT", "Rent"]].map(([v, l]) => (
                  <button key={l} role="tab" aria-selected={tab === v} type="button" onClick={() => setTab(v as typeof tab)} className={cn("flex-1 rounded-lg py-2 transition", tab === v ? "bg-card text-primary shadow" : "text-muted-foreground hover:text-foreground")}>{l}</button>
                ))}
              </div>
              <SmartSearchBar prefix={tab === "SALE" ? "buy " : tab === "RENT" ? "rent " : ""} />
              <div className="mt-3 flex flex-wrap items-center gap-2 px-1 text-sm">
                <span className="text-muted-foreground">Try:</span>
                {quick.map(([label, q]) => (
                  <button key={label} type="button" onClick={() => smart.mutate(q)} disabled={smart.isPending} className="rounded-full border bg-card px-3 py-1 text-xs font-medium transition hover:border-accent/50 hover:bg-accent/5 hover:text-accent">{label}</button>
                ))}
              </div>
            </div>
          </div>

          <div className="reveal hidden space-y-4 lg:block" style={{ animationDelay: "0.15s" }}>
            <div className="glass rounded-3xl p-6">
              <div className="mb-4 flex items-center gap-3"><span className="grid size-11 place-items-center rounded-2xl bg-accent"><Bot className="size-6" /></span><div><p className="font-display text-lg font-semibold">Talk to Maya</p><p className="text-sm text-white/70">AI sales assistant · voice or chat</p></div></div>
              <div className="space-y-2 text-sm">
                <p className="ml-8 rounded-2xl rounded-tr-sm bg-white/90 px-4 py-2.5 text-foreground">3 BHK in Gurgaon under 3 crore?</p>
                <p className="mr-8 rounded-2xl rounded-tl-sm bg-white/15 px-4 py-2.5">We have a park-facing 3 BHK for 2.5 crore and another for 2.76 crore. Want details on either?</p>
              </div>
              <button type="button" onClick={() => window.dispatchEvent(new Event("open-maya"))} className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-white py-3 text-sm font-semibold text-primary transition hover:bg-gold"><Mic className="size-4" /> Start a conversation</button>
            </div>
          </div>
        </div>
      </section>

      {/* ---------- stats band overlapping the hero ---------- */}
      <section className="container relative z-10 -mt-14 md:-mt-16" aria-label="Highlights">
        <ul className="grid grid-cols-2 gap-3 md:grid-cols-4 md:gap-4">
          {[
            [Building2, total.data != null ? `${total.data}` : "—", "homes live right now"],
            [Tag, rentals.data != null ? `${rentals.data}` : "—", "ready-to-rent listings"],
            [Search, `${localities?.length ?? "—"}`, "localities across NCR"],
            [ShieldCheck, "0", "sign-ins needed to enquire"],
          ].map(([Icon, value, label]) => {
            const I = Icon as typeof Building2;
            return (
              <li key={label as string} className="flex items-center gap-4 rounded-2xl border bg-card p-4 shadow-lift transition hover:-translate-y-0.5 md:p-5">
                <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-primary/8 text-primary"><I className="size-5" /></span>
                <div><p className="font-display text-2xl font-bold leading-none md:text-3xl">{value as string}</p><p className="mt-1 text-xs text-muted-foreground md:text-sm">{label as string}</p></div>
              </li>
            );
          })}
        </ul>
      </section>

      <Featured listing="SALE" eyebrow="Just listed" title="Newly listed for sale" link="/properties?listing_type=SALE" />

      {/* ---------- property types ---------- */}
      <section className="container pb-6 pt-4" aria-labelledby="types-h">
        <SectionHead eyebrow="Browse" title="Every kind of home" link="/properties" linkLabel="All homes" />
        <h2 id="types-h" className="sr-only">Browse by property type</h2>
        <ul className="grid auto-rows-[190px] grid-cols-2 gap-4 md:grid-cols-4">
          {TYPES.map(([label, type, img, cls]) => <li key={type} className={cn("contents")}><TypeTile label={label} type={type} img={img} cls={cls} /></li>)}
        </ul>
      </section>

      {/* ---------- Maya spotlight ---------- */}
      <section className="container py-16" aria-labelledby="maya-h">
        <div className="relative isolate overflow-hidden rounded-3xl bg-primary px-6 py-12 text-white shadow-lift md:px-14 md:py-16">
          <div className="bg-grain absolute inset-0 -z-10" />
          <div className="absolute -right-24 -top-24 -z-10 size-96 rounded-full bg-accent/30 blur-3xl" />
          <div className="absolute -bottom-32 left-1/3 -z-10 size-96 rounded-full bg-indigo-400/20 blur-3xl" />
          <div className="grid items-center gap-10 lg:grid-cols-2">
            <div>
              <p className="mb-2 text-xs font-bold uppercase tracking-[0.18em] text-gold">Meet Maya</p>
              <h2 id="maya-h" className="text-3xl font-bold leading-tight text-balance md:text-5xl">An AI sales agent that actually picks up.</h2>
              <p className="mt-4 max-w-lg text-white/75">Ask about price, area, amenities or the neighbourhood by voice or chat. Maya answers only from real listing data, books a callback when she isn’t sure, and hands your details to a human agent.</p>
              <ul className="mt-6 grid gap-3 text-sm sm:grid-cols-2">
                {[[Mic, "Speak naturally — interrupt any time"], [ShieldCheck, "Only quotes real listings"], [CalendarCheck, "Callback booked with name + phone"], [Bot, "No account, no app"]].map(([Icon, t]) => {
                  const I = Icon as typeof Mic;
                  return <li key={t as string} className="flex items-center gap-3"><span className="grid size-8 place-items-center rounded-lg bg-white/10"><I className="size-4 text-gold" /></span>{t as string}</li>;
                })}
              </ul>
              <div className="mt-8 flex flex-wrap gap-3">
                <button type="button" onClick={() => window.dispatchEvent(new Event("open-maya"))} className="inline-flex items-center gap-2 rounded-xl bg-accent px-6 py-3 text-sm font-semibold text-white shadow-lg transition hover:-translate-y-0.5 hover:shadow-xl"><Mic className="size-4" /> Talk to Maya</button>
                <Link to="/properties" className="inline-flex items-center gap-2 rounded-xl bg-white/10 px-6 py-3 text-sm font-semibold transition hover:bg-white/20">Browse homes yourself</Link>
              </div>
            </div>
            <div className="mx-auto w-full max-w-md space-y-3 rounded-3xl bg-white/10 p-5 ring-1 ring-white/15 backdrop-blur">
              {[["u", "Is there a metro near the Janakpuri 2 BHK?"], ["m", "Yes — it lists a metro station nearby, plus 24x7 security and a clubhouse. Shall I book a visit?"], ["u", "What about maintenance charges?"], ["m", "I don’t have that in the listing. A teammate will call you back — may I have your number?"]].map(([who, text], i) => (
                <p key={i} className={cn("max-w-[85%] rounded-2xl px-4 py-2.5 text-sm", who === "u" ? "ml-auto rounded-tr-sm bg-white text-foreground" : "rounded-tl-sm bg-white/15")}>{text}</p>
              ))}
            </div>
          </div>
        </div>
      </section>

      <Featured listing="RENT" eyebrow="For tenants" title="Recently added rentals" link="/properties?listing_type=RENT" />

      {/* ---------- how it works ---------- */}
      <section className="container py-12" aria-labelledby="how-h">
        <SectionHead eyebrow="How it works" title="From search to site visit in three steps" />
        <h2 id="how-h" className="sr-only">How it works</h2>
        <ol className="grid gap-5 md:grid-cols-3">
          {[["Describe it", "Type “2 BHK in Gurgaon under 80 lakh” — filters, locality aliases and budgets are understood for you.", Search], ["Check it", "Ask a listing anything and get cited answers, and see whether the price is fair against nearby homes.", ShieldCheck], ["Enquire in seconds", "Leave a name and phone, tap WhatsApp, or let Maya call it in. No account needed.", CalendarCheck]].map(([t, d, Icon], i) => {
            const I = Icon as typeof Search;
            return (
              <li key={t as string} className="relative rounded-2xl border bg-card p-6 shadow-card transition hover:-translate-y-1 hover:shadow-lift">
                <span className="absolute right-5 top-4 font-display text-6xl font-bold text-primary/[0.06]">{i + 1}</span>
                <span className="mb-4 grid size-12 place-items-center rounded-2xl bg-gradient-to-br from-primary to-indigo-600 text-white"><I className="size-6" /></span>
                <h3 className="font-display text-xl font-semibold">{t as string}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{d as string}</p>
              </li>
            );
          })}
        </ol>
      </section>

      {/* ---------- localities ---------- */}
      <section className="container py-12" aria-labelledby="localities-h">
        <SectionHead eyebrow="Neighbourhoods" title="Explore localities" />
        <h2 id="localities-h" className="sr-only">Explore localities</h2>
        <ul className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-5">
          {localities?.map((l, i) => (
            <li key={l.id}>
              <Link to={`/properties?locality=${l.slug}`} className="group relative block aspect-[4/5] overflow-hidden rounded-2xl bg-muted shadow-card">
                <img {...photo(`/photos/${LOCALITY_PHOTOS[i % LOCALITY_PHOTOS.length]}.jpg`, "(min-width: 1024px) 20vw, 50vw")} alt="" loading="lazy" className="size-full object-cover transition-transform duration-700 group-hover:scale-110" />
                <span className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/10 to-transparent" />
                <span className="absolute inset-x-0 bottom-0 p-4 text-white"><span className="block font-display text-lg font-semibold">{l.name}</span><span className="flex items-center gap-1 text-xs text-white/80 transition group-hover:text-gold">Browse homes <ArrowRight className="size-3" /></span></span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {/* ---------- agent CTA ---------- */}
      <section className="container py-12" aria-labelledby="cta-h">
        <div className="grid overflow-hidden rounded-3xl border bg-card shadow-card md:grid-cols-2">
          <img {...photo("/photos/agent-1.jpg", "(min-width: 768px) 50vw, 100vw")} alt="Agent holding a model house" loading="lazy" className="h-64 w-full object-cover md:h-full" />
          <div className="flex flex-col justify-center gap-4 p-8 md:p-12">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-accent">For agents &amp; owners</p>
            <h2 id="cta-h" className="text-3xl font-bold text-balance md:text-4xl">Selling or renting out a property?</h2>
            <p className="text-muted-foreground">Create an agent account, publish your listing and manage every enquiry — including the ones Maya takes — from one dashboard.</p>
            <Link to="/register" className="inline-flex w-fit items-center gap-2 rounded-xl bg-primary px-6 py-3 text-sm font-semibold text-primary-foreground transition hover:-translate-y-0.5 hover:shadow-lift">List your property <ArrowRight className="size-4" /></Link>
          </div>
        </div>
      </section>
    </>
  );
}
