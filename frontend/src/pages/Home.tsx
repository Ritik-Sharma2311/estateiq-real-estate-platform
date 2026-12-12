import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { PropertyCard } from "@/components/PropertyCard";
import { SmartSearchBar, useSmartSearch } from "@/components/SmartSearchBar";
import { CardGridSkeleton, ErrorState } from "@/components/States";
import { useDocumentTitle, useFavoriteToggle, useLocalities } from "@/hooks/queries";
import { api } from "@/lib/api";
import type { PropertyPage } from "@/types";
import { photo } from "@/lib/photo";

function Featured({ listing, title, link }: { listing: "SALE" | "RENT"; title: string; link: string }) {
  const { isFavorite, toggle } = useFavoriteToggle();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["featured", listing],
    queryFn: () => api<PropertyPage>("/api/v1/properties", { params: { listing_type: listing, page_size: 3, sort: "newest" }, auth: false }),
  });
  return (
    <section className="container py-10 md:py-12" aria-labelledby={`featured-${listing}`}>
      <div className="mb-6 flex items-end justify-between">
        <h2 id={`featured-${listing}`} className="text-2xl font-bold md:text-3xl">{title}</h2>
        <Link to={link} className="flex items-center gap-1 text-sm font-medium text-primary hover:underline">View all <ArrowRight className="size-4" /></Link>
      </div>
      {isLoading ? <CardGridSkeleton count={3} /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {data?.items.map((p) => <PropertyCard key={p.id} property={p} isFavorite={isFavorite(p.id)} onToggleFavorite={toggle} />)}
        </div>
      )}
    </section>
  );
}

const TYPES = [
  ["Apartments", "APARTMENT", "/photos/exterior-apartment-1.jpg"],
  ["Villas", "VILLA", "/photos/exterior-villa-2.jpg"],
  ["Independent houses", "INDEPENDENT_HOUSE", "/photos/exterior-house-1.jpg"],
  ["Builder floors", "BUILDER_FLOOR", "/photos/exterior-house-2.jpg"],
] as const;

export default function Home() {
  useDocumentTitle("Find your next home in Delhi NCR");
  const { data: localities } = useLocalities();
  const smart = useSmartSearch();

  return (
    <>
      <section className="relative isolate bg-slate-900">
        <img {...photo("/photos/hero.jpg", "100vw")} alt="" aria-hidden="true" fetchPriority="high" className="absolute inset-0 -z-10 size-full object-cover" />
        <div className="absolute inset-0 -z-10 bg-gradient-to-t from-black/70 via-black/35 to-black/20" />
        <div className="container flex min-h-[540px] flex-col justify-end pb-12 pt-24 text-white md:min-h-[600px]">
          <h1 className="max-w-3xl text-4xl font-extrabold leading-[1.08] tracking-tight md:text-6xl">Homes for sale and rent across Delhi&nbsp;NCR</h1>
          <p className="mt-4 max-w-xl text-lg text-white/85">Search by filters, on the map, or just type what you are looking for.</p>
          <div className="mt-8 max-w-3xl rounded-lg bg-white p-3 shadow-xl">
            <SmartSearchBar />
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 px-1 text-sm text-muted-foreground">
              <span>Try:</span>
              {[["2 BHK for rent in Dwarka", "2 BHK for rent in Dwarka"], ["Villa in Gurugram", "villa in Gurugram"], ["Under 50 lakh in Noida", "buy under 50 lakh in Noida"]].map(([label, q]) => (
                <button key={label} type="button" onClick={() => smart.mutate(q)} disabled={smart.isPending} className="font-medium text-foreground underline-offset-4 hover:underline">{label}</button>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="border-b bg-card" aria-label="Highlights">
        <ul className="container grid grid-cols-2 gap-4 py-6 text-center md:grid-cols-4">
          {[["Verified listings", "Every home reviewed by an agent"], ["Talk to Maya", "AI assistant, by voice or chat"], ["No sign-in to enquire", "Just a name and phone"], ["Price check", "See if a price is fair"]].map(([t, d]) => (
            <li key={t}><p className="text-sm font-semibold">{t}</p><p className="text-xs text-muted-foreground">{d}</p></li>
          ))}
        </ul>
      </section>

      <Featured listing="SALE" title="Newly listed for sale" link="/properties?listing_type=SALE" />

      <section className="container pb-6" aria-labelledby="types-h">
        <h2 id="types-h" className="mb-6 text-2xl font-bold md:text-3xl">Browse by property type</h2>
        <ul className="grid grid-cols-2 gap-4 md:grid-cols-4">
          {TYPES.map(([label, type, img]) => (
            <li key={type}>
              <Link to={`/properties?property_type=${type}`} className="group relative block aspect-[4/5] overflow-hidden rounded-lg bg-muted">
                <img {...photo(img, "(min-width: 768px) 25vw, 50vw")} alt="" loading="lazy" className="size-full object-cover transition-transform duration-500 group-hover:scale-105" />
                <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/75 to-transparent p-4 pt-16 text-lg font-semibold text-white">{label}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <Featured listing="RENT" title="Recently added rentals" link="/properties?listing_type=RENT" />

      <section className="container py-10" aria-labelledby="cta-h">
        <div className="grid overflow-hidden rounded-lg border bg-card md:grid-cols-2">
          <img {...photo("/photos/agent-1.jpg", "(min-width: 768px) 50vw, 100vw")} alt="Agent holding a model house" loading="lazy" className="h-64 w-full object-cover md:h-full" />
          <div className="flex flex-col justify-center gap-4 p-8 md:p-12">
            <h2 id="cta-h" className="text-2xl font-bold md:text-3xl">Selling or renting out a property?</h2>
            <p className="text-muted-foreground">Create an agent account, publish your listing and manage every enquiry from one dashboard.</p>
            <Link to="/register" className="inline-flex w-fit items-center gap-2 rounded-md bg-primary px-5 py-2.5 text-sm font-semibold text-primary-foreground hover:opacity-90">List your property <ArrowRight className="size-4" /></Link>
          </div>
        </div>
      </section>

      <section className="border-t bg-secondary/50 py-12" aria-labelledby="localities-h">
        <div className="container">
          <h2 id="localities-h" className="mb-5 text-2xl font-bold">Explore localities</h2>
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-5">
            {localities?.map((l) => (
              <li key={l.id}>
                <Link to={`/properties?locality=${l.slug}`} className="group flex items-center justify-between rounded-xl border bg-card px-4 py-3 text-sm font-medium shadow-sm transition hover:-translate-y-0.5 hover:border-primary/30 hover:shadow-md">
                  {l.name}<ArrowRight className="size-4 text-muted-foreground transition group-hover:translate-x-0.5 group-hover:text-accent" />
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </>
  );
}
