import { ArrowLeftRight, Bath, BedDouble, Heart, MapPin, Maximize } from "lucide-react";
import { memo } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { bhkLabel, formatArea, formatDistance, formatPrice, pricePerSqft, titleCase } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useCompare } from "@/stores/compare";
import type { PropertySummary } from "@/types";
import { photo } from "@/lib/photo";

interface Props {
  property: PropertySummary;
  isFavorite: boolean;
  onToggleFavorite: (id: string) => void;
  highlighted?: boolean;
  onHover?: (id: string | null) => void;
}

export const FALLBACK_IMAGE = "/photos/exterior-apartment-1.jpg";

export const PropertyCard = memo(function PropertyCard({ property: p, isFavorite, onToggleFavorite, highlighted, onHover }: Props) {
  const compared = useCompare((s) => s.ids.includes(p.id));
  const toggleCompare = useCompare((s) => s.toggle);
  const unavailable = !["ACTIVE", "UNDER_OFFER"].includes(p.status);

  return (
    <article
      id={`property-${p.id}`}
      onMouseEnter={() => onHover?.(p.id)}
      onMouseLeave={() => onHover?.(null)}
      className={cn("group relative overflow-hidden rounded-2xl border bg-card shadow-card transition-all duration-300 hover:-translate-y-1 hover:border-primary/20 hover:shadow-lift", highlighted && "ring-2 ring-accent")}
    >
      <Link to={`/properties/${p.id}`} className="block" aria-label={`${p.title}, ${formatPrice(p.price, p.listing_type)}`}>
        <div className="relative aspect-[4/3] overflow-hidden bg-muted">
          <img
            {...photo(p.primary_image_url ?? FALLBACK_IMAGE, "(min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw")}
            alt={p.images[0]?.alt_text || p.title}
            loading="lazy"
            onError={(e) => {
              if (!e.currentTarget.src.endsWith(FALLBACK_IMAGE)) e.currentTarget.src = FALLBACK_IMAGE;
            }}
            className="size-full object-cover transition-transform duration-700 group-hover:scale-110"
          />
          <div className="pointer-events-none absolute inset-x-0 bottom-0 h-28 bg-gradient-to-t from-black/70 via-black/25 to-transparent" />
          <div className="absolute left-3 top-3 flex flex-wrap gap-1.5">
            <span className={cn("rounded-full px-3 py-1 text-[11px] font-bold uppercase tracking-wider shadow-md", p.listing_type === "SALE" ? "bg-white text-primary" : "bg-gold text-amber-950")}>{p.listing_type === "SALE" ? "For sale" : "For rent"}</span>
            {p.status !== "ACTIVE" && <Badge variant={unavailable ? "danger" : "warning"}>{titleCase(p.status)}</Badge>}
          </div>
          <div className="absolute inset-x-4 bottom-3 flex items-end justify-between text-white">
            <p className="font-display text-2xl font-bold leading-none drop-shadow">{formatPrice(p.price, p.listing_type)}</p>
            {p.listing_type === "SALE" && p.area_sqft > 0 && <p className="text-xs font-medium text-white/85">₹{pricePerSqft(p.price, p.area_sqft).toLocaleString("en-IN")}/sq ft</p>}
          </div>
        </div>
        <div className="space-y-2.5 p-4">
          <h3 className="line-clamp-1 text-[15px] font-semibold leading-snug">{p.title}</h3>
          <p className="flex items-center gap-1 text-sm text-muted-foreground">
            <MapPin className="size-3.5 text-accent" aria-hidden="true" /> {p.locality.name}
            <span className="text-border">•</span> <span className="text-xs">{titleCase(p.property_type)}</span>
            {p.distance_m != null && <span className="ml-1 text-xs">· {formatDistance(p.distance_m)} away</span>}
          </p>
          <ul className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px]">
            <li className="flex items-center gap-1.5 rounded-lg bg-primary/[0.06] px-2 py-1.5 font-semibold text-primary"><BedDouble className="size-3.5" aria-hidden="true" />{bhkLabel(p.bedrooms, p.property_type)}</li>
            {p.bathrooms > 0 && <li className="flex items-center gap-1.5 rounded-lg bg-secondary px-2 py-1.5 text-muted-foreground"><Bath className="size-3.5" aria-hidden="true" />{p.bathrooms} bath</li>}
            <li className="flex items-center gap-1.5 rounded-lg bg-secondary px-2 py-1.5 text-muted-foreground"><Maximize className="size-3.5" aria-hidden="true" />{formatArea(p.area_sqft)}</li>
          </ul>
        </div>
      </Link>
      <div className="absolute right-3 top-3 flex gap-1.5">
        <button
          type="button"
          onClick={() => {
            const r = toggleCompare(p.id);
            if (r === "full") toast.error("You can compare up to 4 properties");
            else toast.success(r === "added" ? "Added to compare" : "Removed from compare");
          }}
          aria-pressed={compared}
          aria-label={compared ? `Remove ${p.title} from compare` : `Add ${p.title} to compare`}
          className={cn("grid size-9 place-items-center rounded-full bg-white/90 shadow-md backdrop-blur transition hover:scale-110 hover:bg-white", compared && "bg-primary text-primary-foreground hover:bg-primary")}
        >
          <ArrowLeftRight className="size-4" />
        </button>
        <button
          type="button"
          onClick={() => onToggleFavorite(p.id)}
          aria-pressed={isFavorite}
          aria-label={isFavorite ? `Remove ${p.title} from favourites` : `Save ${p.title} to favourites`}
          className="grid size-9 place-items-center rounded-full bg-white/90 shadow-md backdrop-blur transition hover:scale-110 hover:bg-white"
        >
          <Heart className={cn("size-4", isFavorite && "fill-red-500 text-red-500")} />
        </button>
      </div>
    </article>
  );
});
