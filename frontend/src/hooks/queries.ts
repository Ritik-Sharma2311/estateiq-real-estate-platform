import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/stores/auth";
import type { Amenity, Favorite, Locality, NotificationPage } from "@/types";

export function useLocalities() {
  return useQuery({ queryKey: ["localities"], queryFn: () => api<Locality[]>("/api/v1/localities", { auth: false }), staleTime: Infinity });
}

export function useAmenities() {
  return useQuery({ queryKey: ["amenities"], queryFn: () => api<Amenity[]>("/api/v1/amenities", { auth: false }), staleTime: Infinity });
}

export function useFavorites() {
  const loggedIn = Boolean(useAuth((s) => s.accessToken));
  return useQuery({ queryKey: ["favorites"], queryFn: () => api<Favorite[]>("/api/v1/favorites"), enabled: loggedIn });
}

export function useFavoriteToggle() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const user = useAuth((s) => s.user);
  const { data } = useFavorites();
  const ids = new Set((data ?? []).map((f) => f.property_id));

  const mutation = useMutation({
    mutationFn: ({ id, add }: { id: string; add: boolean }) =>
      add ? api(`/api/v1/favorites/${id}`, { method: "PUT" }) : api(`/api/v1/favorites/${id}`, { method: "DELETE" }),
    onMutate: async ({ id, add }) => {
      await qc.cancelQueries({ queryKey: ["favorites"] });
      const previous = qc.getQueryData<Favorite[]>(["favorites"]);
      qc.setQueryData<Favorite[]>(["favorites"], (old = []) =>
        add ? [{ property_id: id, created_at: new Date().toISOString() }, ...old] : old.filter((f) => f.property_id !== id),
      );
      return { previous };
    },
    onError: (err, _vars, ctx) => {
      qc.setQueryData(["favorites"], ctx?.previous);
      toast.error(errorMessage(err));
    },
    onSuccess: (_d, { add }) => toast.success(add ? "Saved to your favourites" : "Removed from favourites"),
    onSettled: () => qc.invalidateQueries({ queryKey: ["favorites"] }),
  });

  const toggle = useCallback(
    (id: string) => {
      if (!user) {
        toast.info("Sign in to save properties");
        navigate("/login", { state: { from: location.pathname + location.search } });
        return;
      }
      if (user.role !== "CONSUMER") {
        toast.info("Favourites are available on consumer accounts");
        return;
      }
      mutation.mutate({ id, add: !ids.has(id) });
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [user, ids.size, mutation],
  );

  return { isFavorite: (id: string) => ids.has(id), toggle, ids };
}

export function useUnreadCount() {
  const loggedIn = Boolean(useAuth((s) => s.accessToken));
  return useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => api<NotificationPage>("/api/v1/notifications", { params: { page_size: 1 } }),
    enabled: loggedIn,
    refetchInterval: 30_000,
    select: (d) => d.unread,
  });
}

export function useDocumentTitle(title: string) {
  useEffect(() => {
    document.title = `${title} · EstateIQ`;
  }, [title]);
}
