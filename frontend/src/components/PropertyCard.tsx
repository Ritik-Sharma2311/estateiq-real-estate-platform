import { ArrowLeftRight, Bath, BedDouble, Heart, MapPin, Maximize } from "lucide-react";
import { memo } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { bhkLabel, formatArea, formatDistance, formatPrice, titleCase } from "@/lib/format";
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
      className={cn("group relative overflow-hidden rounded-lg border bg-card transition-shadow hover:shadow-md", highlighted && "ring-2 ring-accent")}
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
            className="size-full object-cover transition-transform duration-500 group-hover:scale-105"
          />
          <div className="absolute left-3 top-3 flex flex-wrap gap-1.5">
            <span className="rounded bg-white/95 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-foreground">{p.listing_type === "SALE" ? "For sale" : "For rent"}</span>
            {p.status !== "ACTIVE" && <Badge variant={unavailable ? "danger" : "warning"}>{titleCase(p.status)}</Badge>}
          </div>
        </div>
        <div className="space-y-2 p-4">
          <p className="text-xl font-bold tracking-tight">{formatPrice(p.price, p.listing_type)}</p>
          <h3 className="line-clamp-1 text-sm font-medium">{p.title}</h3>
          <p className="flex items-center gap-1 text-sm text-muted-foreground">
            <MapPin className="size-3.5" aria-hidden="true" /> {p.locality.name}
            {p.distance_m != null && <span className="ml-1 text-xs">· {formatDistance(p.distance_m)} away</span>}
          </p>
          <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t pt-3 text-xs text-muted-foreground">
            <li className="flex items-center gap-1"><BedDouble className="size-3.5" aria-hidden="true" />{bhkLabel(p.bedrooms, p.property_type)}</li>
            {p.bathrooms > 0 && <li className="flex items-center gap-1"><Bath className="size-3.5" aria-hidden="true" />{p.bathrooms} bath</li>}
            <li className="flex items-center gap-1"><Maximize className="size-3.5" aria-hidden="true" />{formatArea(p.area_sqft)}</li>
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
          className={cn("grid size-9 place-items-center rounded-full bg-white/90 shadow transition hover:bg-white", compared && "bg-primary text-primary-foreground hover:bg-primary")}
        >
          <ArrowLeftRight className="size-4" />
        </button>
        <button
          type="button"
          onClick={() => onToggleFavorite(p.id)}
          aria-pressed={isFavorite}
          aria-label={isFavorite ? `Remove ${p.title} from favourites` : `Save ${p.title} to favourites`}
          className="grid size-9 place-items-center rounded-full bg-white/90 shadow transition hover:bg-white"
        >
          <Heart className={cn("size-4", isFavorite && "fill-red-500 text-red-500")} />
        </button>
      </div>
    </article>
  );
});
