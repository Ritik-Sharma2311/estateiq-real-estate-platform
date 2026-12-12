import { useMutation } from "@tanstack/react-query";
import { Loader2, Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, errorMessage } from "@/lib/api";
import type { SmartSearchResult } from "@/types";

export function filtersToSearch(f: SmartSearchResult["filters"], unknown: string[] = []): URLSearchParams {
  const p = new URLSearchParams();
  if (f.listing_type) p.set("listing_type", f.listing_type);
  f.property_type.forEach((v) => p.append("property_type", v));
  f.bedrooms.forEach((v) => p.append("bedrooms", String(v)));
  f.locality.forEach((v) => p.append("locality", v));
  // A place we have no listings for stays in the URL, so the results page can say so instead of showing everything.
  unknown.forEach((v) => p.append("locality", v));
  if (f.min_price) p.set("min_price", String(Math.round(Number(f.min_price))));
  if (f.max_price) p.set("max_price", String(Math.round(Number(f.max_price))));
  if (f.furnishing_status) p.set("furnishing_status", f.furnishing_status);
  if (f.q) p.set("q", f.q);
  return p;
}

export function useSmartSearch() {
  const navigate = useNavigate();
  return useMutation({
    mutationFn: (query: string) => api<SmartSearchResult>("/api/v1/properties/smart-search", { method: "POST", body: { query }, auth: false }),
    onSuccess: (result) => {
      toast.success(`Showing: ${result.summary}`);
      result.notes?.forEach((n) => toast.info(n));
      navigate(`/properties?${filtersToSearch(result.filters, result.unknown_locations ?? []).toString()}`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
}

export function SmartSearchBar({ initial = "", compact = false, prefix = "" }: { initial?: string; compact?: boolean; prefix?: string }) {
  const [text, setText] = useState(initial);
  const mutation = useSmartSearch();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const value = text.trim();
    if (value.length < 2) {
      toast.error("Describe what you are looking for, e.g. “2 BHK for rent in Dwarka under 30k”");
      return;
    }
    mutation.mutate(prefix && !/\b(buy|sale|rent|lease)\b/i.test(value) ? `${prefix}${value}` : value);
  };

  return (
    <form onSubmit={submit} role="search" aria-label="Smart search" className="flex w-full gap-2">
      <div className="relative flex-1">
        <Input
          value={text}
          onChange={(e) => setText(e.target.value)}
          aria-label="Describe your ideal home"
          placeholder="Try “3 BHK apartment in Gurugram under 2 crore”"
          className={compact ? "" : "h-12 text-base"}
          maxLength={300}
        />
      </div>
      <Button type="submit" variant="accent" size={compact ? "default" : "lg"} disabled={mutation.isPending}>
        {mutation.isPending ? <Loader2 className="animate-spin" /> : <Search />}
        <span className="hidden sm:inline">Search</span>
      </Button>
    </form>
  );
}
