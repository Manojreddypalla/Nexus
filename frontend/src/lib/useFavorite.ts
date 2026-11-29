import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "./api";
import { invalidateLibraryViews, isLibraryQuery } from "./libraryQueries";

type FavoriteItem = { id: string; is_favorite: boolean };
const pendingIds = new Set<string>();

// Preserve references for unchanged branches so unrelated cards need not render again.
function patchFavorite(value: any, id: string, favorite: boolean): any {
  if (!value || typeof value !== "object") return value;
  if (Array.isArray(value)) {
    const next = value.map(item => patchFavorite(item, id, favorite));
    return next.some((item, index) => item !== value[index]) ? next : value;
  }
  let result = value;
  for (const [key, child] of Object.entries(value)) {
    const next = key === "is_favorite" && value.id === id ? favorite : patchFavorite(child, id, favorite);
    if (next !== child) {
      if (result === value) result = { ...value };
      result[key] = next;
    }
  }
  return result;
}

function updateData(data: any, id: string, favorite: boolean, delta: number, favoritesOnly: boolean) {
  let next = patchFavorite(data, id, favorite);
  if (next && typeof next.favorites_count === "number") next = { ...next, favorites_count: Math.max(0, next.favorites_count + delta) };
  if (favoritesOnly && !favorite && Array.isArray(next?.items)) {
    const items = next.items.filter((item: any) => item.id !== id);
    if (items.length !== next.items.length) next = { ...next, items, total: Math.max(0, next.total - 1) };
  }
  return next;
}

export function useFavorite() {
  const client = useQueryClient();
  const mutation = useMutation({
    networkMode: "always",
    mutationFn: ({ id, favorite }: { id: string; favorite: boolean; previous: boolean }) => {
      if (!navigator.onLine) throw new Error("Device is offline. The favorite was not saved.");
      return apiFetch(`/library/${id}`, { method: "PATCH", body: JSON.stringify({ is_favorite: favorite }) });
    },
    onMutate: async variables => {
      await client.cancelQueries({ predicate: query => isLibraryQuery(query.queryKey) });
      const snapshots = client.getQueryCache().findAll({ predicate: query => isLibraryQuery(query.queryKey) })
        .map(query => ({ key: query.queryKey, data: query.state.data as any, favoritesOnly: query.meta?.favoritesOnly === true }));
      for (const snapshot of snapshots) {
        client.setQueryData(snapshot.key, updateData(snapshot.data, variables.id, variables.favorite, variables.favorite ? 1 : -1, snapshot.favoritesOnly));
      }
      return snapshots;
    },
    onError: (_error, variables, snapshots) => {
      for (const snapshot of snapshots || []) {
        client.setQueryData(snapshot.key, (current: any) => {
          let restored = updateData(current, variables.id, variables.previous, variables.previous ? 1 : -1, false);
          const originalIndex = snapshot.data?.items?.findIndex((item: any) => item.id === variables.id) ?? -1;
          if (snapshot.favoritesOnly && originalIndex >= 0 && Array.isArray(restored?.items) && !restored.items.some((item: any) => item.id === variables.id)) {
            const items = [...restored.items];
            items.splice(originalIndex, 0, snapshot.data.items[originalIndex]);
            restored = { ...restored, items, total: restored.total + 1 };
          }
          return restored;
        });
      }
    },
    onSettled: (_data, _error, variables) => {
      pendingIds.delete(variables.id);
      if (pendingIds.size === 0) {
        if (navigator.onLine) void invalidateLibraryViews(client);
        else void client.invalidateQueries({ predicate: query => isLibraryQuery(query.queryKey), refetchType: "none" });
      }
    },
  });
  return {
    toggleFavorite: (item: FavoriteItem) => {
      if (pendingIds.has(item.id)) return;
      pendingIds.add(item.id);
      mutation.mutate({ id: item.id, favorite: !item.is_favorite, previous: item.is_favorite });
    },
    error: mutation.error,
  };
}
