import type { ListingType, PropertyType } from "@/types";

const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

/** 12500000 -> "₹1.25 Cr", 8500000 -> "₹85 L"; rentals append "/mo". */
export function formatPrice(value: string | number, listing?: ListingType): string {
  const n = Number(value);
  let text: string;
  if (listing === "RENT") text = `₹${inr.format(n)}`;
  else if (n >= 1e7) text = `₹${trim(n / 1e7)} Cr`;
  else if (n >= 1e5) text = `₹${trim(n / 1e5)} L`;
  else text = `₹${inr.format(n)}`;
  return listing === "RENT" ? `${text}/mo` : text;
}

function trim(n: number): string {
  return n.toFixed(2).replace(/\.?0+$/, "");
}

export function formatArea(sqft: number): string {
  return `${inr.format(sqft)} sq ft`;
}

export function pricePerSqft(price: string, area: number): number {
  return Math.round(Number(price) / area);
}

export function formatDate(iso: string, withTime = false): string {
  return new Date(iso).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}

export function titleCase(value: string): string {
  return value
    .toLowerCase()
    .split("_")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

export function bhkLabel(bedrooms: number, type: PropertyType): string {
  if (type === "PLOT") return "Plot";
  if (bedrooms === 0) return "Studio";
  return `${bedrooms} BHK`;
}

export function formatDistance(meters: number): string {
  return meters < 1000 ? `${Math.round(meters)} m` : `${(meters / 1000).toFixed(1)} km`;
}

export const PROPERTY_TYPES: PropertyType[] = ["APARTMENT", "BUILDER_FLOOR", "VILLA", "INDEPENDENT_HOUSE", "STUDIO", "PLOT"];
