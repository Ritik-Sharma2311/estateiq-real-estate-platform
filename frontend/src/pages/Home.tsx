import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Heart, MapPinned, SearchCheck, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { PropertyCard } from "@/components/PropertyCard";
import { SmartSearchBar } from "@/components/SmartSearchBar";
import { CardGridSkeleton, ErrorState } from "@/components/States";
import { Button } from "@/components/ui/button";
import { useDocumentTitle, useFavoriteToggle, useLocalities } from "@/hooks/queries";
import { api } from "@/lib/api";
import type { PropertyPage } from "@/types";

function Featured({ listing, title, link }: { listing: "SALE" | "RENT"; title: string; link: string }) {
  const { isFavorite, toggle } = useFavoriteToggle();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["featured", listing],
    queryFn: () => api<PropertyPage>("/api/v1/properties", { params: { listing_type: listing, page_size: 3, sort: "newest" }, auth: false }),
  });
  return (
    <section className="container py-12" aria-labelledby={`featured-${listing}`}>
      <div className="mb-6 flex items-end justify-between">
        <h2 id={`featured-${listing}`} className="text-3xl font-bold">{title}</h2>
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

export default function Home() {
  useDocumentTitle("Find your next home in Delhi NCR");
  const { data: localities } = useLocalities();
  const { data: total } = useQuery({
    queryKey: ["total-listings"],
    queryFn: () => api<PropertyPage>("/api/v1/properties", { params: { page_size: 1 }, auth: false }),
    select: (d) => d.total,
  });

  return (
    <>
      <section className="relative overflow-hidden bg-primary text-primary-foreground">
        <img src="/demo/home-7.svg" alt="" aria-hidden="true" className="absolute inset-0 size-full object-cover opacity-25" />
        <div className="absolute inset-0 bg-gradient-to-r from-primary via-primary/90 to-primary/30" />
        <div className="container relative py-20 md:py-28">
          <p className="mb-4 inline-block rounded-full bg-white/10 px-3 py-1 text-xs font-medium tracking-wide">DELHI NCR · SALE &amp; RENT</p>
          <h1 className="max-w-2xl text-4xl font-bold leading-tight md:text-6xl">Find a home that fits your life, not just your budget.</h1>
          <p className="mt-5 max-w-xl text-lg text-primary-foreground/80">Describe what you want in plain words, then compare, shortlist and enquire in one place.</p>
          <div className="mt-8 max-w-2xl rounded-2xl bg-white/10 p-3 backdrop-blur">
            <SmartSearchBar />
            <div className="mt-3 flex flex-wrap items-center gap-2 px-1 text-xs text-primary-foreground/80">
              Popular:
              {[["2 BHK for rent in Dwarka", "2 BHK for rent in Dwarka"], ["Villa in Gurugram", "villa in Gurugram"], ["Under 50 lakh in Noida", "buy under 50 lakh in Noida"]].map(([label, q]) => (
                <Link key={label} to={`/properties?q=${encodeURIComponent(q)}`} className="rounded-full border border-white/30 px-3 py-1 hover:bg-white/15">{label}</Link>
              ))}
            </div>
          </div>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button size="lg" variant="accent" asChild><Link to="/properties?listing_type=SALE">Browse homes for sale</Link></Button>
            <Button size="lg" variant="outline" className="border-white/40 bg-transparent text-white hover:bg-white/10" asChild><Link to="/properties?listing_type=RENT">Find a rental</Link></Button>
          </div>
        </div>
      </section>

      <section className="container -mt-8 relative z-10">
        <dl className="grid grid-cols-2 gap-4 rounded-2xl border bg-card p-6 shadow-card md:grid-cols-4">
          {[[total ? `${total}+` : "100+", "Sample listings"], [String(localities?.length ?? 9), "Localities"], ["7", "Property types & filters"], ["2", "Cities of NCR covered"]].map(([v, l]) => (
            <div key={l}><dt className="text-sm text-muted-foreground">{l}</dt><dd className="font-serif text-3xl font-bold text-primary">{v}</dd></div>
          ))}
        </dl>
      </section>

      <Featured listing="SALE" title="Newly listed for sale" link="/properties?listing_type=SALE" />
      <section className="bg-secondary/60 py-14" aria-labelledby="localities-h">
        <div className="container">
          <h2 id="localities-h" className="mb-6 text-3xl font-bold">Explore by locality</h2>
          <ul className="flex flex-wrap gap-3">
            {localities?.map((l) => (
              <li key={l.id}><Link to={`/properties?locality=${l.slug}`} className="inline-flex items-center gap-2 rounded-full border bg-card px-4 py-2 text-sm font-medium shadow-sm hover:border-primary hover:text-primary"><MapPinned className="size-4" /> {l.name}</Link></li>
            ))}
          </ul>
        </div>
      </section>
      <Featured listing="RENT" title="Fresh rentals" link="/properties?listing_type=RENT" />

      <section className="container py-12" aria-labelledby="how-h">
        <h2 id="how-h" className="mb-8 text-center text-3xl font-bold">How EstateIQ works</h2>
        <div className="grid gap-6 md:grid-cols-3">
          {[
            [SearchCheck, "Search your way", "Use filters, the map, or describe your ideal home in a sentence."],
            [Heart, "Shortlist & compare", "Save favourites and compare up to four homes side by side."],
            [ShieldCheck, "Enquire with confidence", "Message the agent, request a viewing and track every update."],
          ].map(([Icon, title, text]) => {
            const I = Icon as typeof SearchCheck;
            return (
              <div key={title as string} className="rounded-xl border bg-card p-6 shadow-card">
                <span className="mb-4 grid size-11 place-items-center rounded-xl bg-primary/10 text-primary"><I className="size-5" /></span>
                <h3 className="mb-1 font-serif text-lg font-semibold">{title as string}</h3>
                <p className="text-sm text-muted-foreground">{text as string}</p>
              </div>
            );
          })}
        </div>
      </section>
    </>
  );
}
