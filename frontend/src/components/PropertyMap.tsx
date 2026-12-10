import maplibregl, { type Map as MapLibreMap, type Marker } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { MapPinOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { formatPrice } from "@/lib/format";
import { cn } from "@/lib/utils";

export interface MapPoint {
  id: string;
  lat: number;
  lon: number;
  label: string;
  price: string;
  listing: "SALE" | "RENT";
}

interface Props {
  points: MapPoint[];
  highlightedId?: string | null;
  onSelect?: (id: string) => void;
  onSearchArea?: (center: { lat: number; lon: number }) => void;
  className?: string;
  interactive?: boolean;
}

const TILE_URL = import.meta.env.VITE_MAP_TILE_URL ?? "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const DEFAULT_CENTER: [number, number] = [77.15, 28.6];

function mapStyle(): maplibregl.StyleSpecification {
  return {
    version: 8,
    sources: { base: { type: "raster", tiles: [TILE_URL], tileSize: 256, attribution: "© OpenStreetMap contributors", maxzoom: 19 } },
    layers: [
      { id: "bg", type: "background", paint: { "background-color": "#e6efe9" } },
      { id: "base", type: "raster", source: "base" },
    ],
  };
}

export default function PropertyMap({ points, highlightedId, onSelect, onSearchArea, className, interactive = true }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markers = useRef<Map<string, { marker: Marker; el: HTMLButtonElement }>>(new Map());
  const [failed, setFailed] = useState(false);
  const [tilesDown, setTilesDown] = useState(false);
  const onSelectRef = useRef(onSelect);
  useEffect(() => {
    onSelectRef.current = onSelect;
  });

  useEffect(() => {
    if (!container.current) return;
    try {
      const map = new maplibregl.Map({ container: container.current, style: mapStyle(), center: DEFAULT_CENTER, zoom: 9.5, interactive, attributionControl: { compact: true } });
      if (interactive) map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
      map.on("error", (e) => {
        if ((e as { sourceId?: string }).sourceId === "base") setTilesDown(true);
      });
      mapRef.current = map;
    } catch {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- WebGL availability is only known after attempting to create the map
      setFailed(true);
    }
    const currentMarkers = markers.current;
    return () => {
      currentMarkers.clear();
      mapRef.current?.remove();
      mapRef.current = null;
    };
  }, [interactive]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const existing = markers.current;
    const wanted = new Set(points.map((p) => p.id));
    for (const [id, { marker }] of existing) {
      if (!wanted.has(id)) {
        marker.remove();
        existing.delete(id);
      }
    }
    for (const p of points) {
      if (existing.has(p.id)) continue;
      const el = document.createElement("button");
      el.type = "button";
      el.setAttribute("aria-label", `${p.label}, ${formatPrice(p.price, p.listing)}`);
      el.dataset.testid = "map-marker";
      el.className = "rounded-full border-2 border-white bg-primary px-2 py-0.5 text-xs font-semibold text-white shadow-lg transition-transform hover:scale-110";
      el.textContent = formatPrice(p.price, p.listing).replace("/mo", "");
      el.addEventListener("click", () => onSelectRef.current?.(p.id));
      const marker = new maplibregl.Marker({ element: el }).setLngLat([p.lon, p.lat]).addTo(map);
      existing.set(p.id, { marker, el });
    }
    if (points.length > 0) {
      const bounds = new maplibregl.LngLatBounds();
      points.forEach((p) => bounds.extend([p.lon, p.lat]));
      map.fitBounds(bounds, { padding: 60, maxZoom: 14, duration: 400 });
    }
  }, [points]);

  useEffect(() => {
    for (const [id, { el }] of markers.current) {
      el.classList.toggle("bg-accent", id === highlightedId);
      el.classList.toggle("text-accent-foreground", id === highlightedId);
      el.classList.toggle("z-10", id === highlightedId);
      el.classList.toggle("scale-125", id === highlightedId);
    }
  }, [highlightedId, points]);

  if (failed) {
    return (
      <div className={cn("flex flex-col items-center justify-center gap-2 rounded-xl border bg-secondary p-6 text-center text-sm text-muted-foreground", className)} role="status">
        <MapPinOff className="size-6" />
        Interactive map isn&apos;t available on this device. Use the list view to browse properties.
      </div>
    );
  }

  return (
    <div className={cn("relative overflow-hidden rounded-xl border", className)}>
      <div ref={container} className="size-full min-h-[320px]" aria-label="Map of property locations" role="region" />
      {tilesDown && (
        <p className="absolute bottom-8 left-3 max-w-[16rem] rounded-md bg-card/95 px-3 py-2 text-xs text-muted-foreground shadow" role="status">
          Map tiles are unavailable right now. Property pins are still shown.
        </p>
      )}
      {onSearchArea && (
        <Button
          size="sm"
          variant="outline"
          className="absolute left-1/2 top-3 -translate-x-1/2 shadow"
          onClick={() => {
            const c = mapRef.current?.getCenter();
            if (c) onSearchArea({ lat: c.lat, lon: c.lng });
          }}
        >
          Search this area
        </Button>
      )}
    </div>
  );
}
