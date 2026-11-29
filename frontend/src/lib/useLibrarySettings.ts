import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { apiFetch, getToken } from "./api";
import { getServerUrlSync } from "./serverConfig";

export type LibrarySettings = {
  sort_by: string;
  sort_dir: "asc" | "desc";
  view_mode: "grid" | "list" | "compact";
  card_size: "small" | "medium" | "large";
};

function cacheKey(scope: string) {
  let account = "local";
  try { account = JSON.parse(atob(getToken()!.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).sub; } catch { /* no saved session */ }
  return `nexus.library-settings:${getServerUrlSync() || window.location.origin}:${account}:${scope}`;
}

function readSaved(key: string): Partial<LibrarySettings> {
  try {
    const saved = JSON.parse(localStorage.getItem(key) || "{}");
    return saved && typeof saved === "object" && !Array.isArray(saved) ? saved : {};
  } catch { return {}; }
}

export function useLibrarySettings(scope: "gaming" | "library" | "watch" | "read", defaultSort = "title") {
  const client = useQueryClient();
  const key = cacheKey(scope);
  const preferences = useQuery({ queryKey: ["preferences"], queryFn: ({ signal }) => apiFetch<any>("/system/preferences", { signal }) });
  useEffect(() => {
    const current = preferences.data?.library_settings?.[scope];
    if (current) { try { localStorage.setItem(key, JSON.stringify(current)); } catch { /* optional cache */ } }
  }, [preferences.data?.library_settings?.[scope], key, scope]);
  const mutation = useMutation({
    mutationKey: ["library-settings", scope],
    scope: { id: `library-settings:${scope}` },
    mutationFn: (changes: Partial<LibrarySettings>) => apiFetch(`/system/library-preferences/${scope}`, { method: "PATCH", body: JSON.stringify(changes) }),
    onMutate: async changes => {
      await client.cancelQueries({ queryKey: ["preferences"] });
      const previous = client.getQueryData<any>(["preferences"]);
      const before = previous?.library_settings?.[scope] || readSaved(key);
      const next = { ...before, ...changes };
      client.setQueryData(["preferences"], { ...previous, library_settings: { ...previous?.library_settings, [scope]: next } });
      try { localStorage.setItem(key, JSON.stringify(next)); } catch { /* server persistence remains available */ }
      return before;
    },
    onError: (_error, changes, before) => {
      client.setQueryData(["preferences"], (current: any) => {
        const settings = { ...current?.library_settings?.[scope] };
        for (const field of Object.keys(changes) as (keyof LibrarySettings)[]) {
          if (settings[field] === changes[field]) {
            if (before?.[field] === undefined) delete settings[field];
            else settings[field] = before[field];
          }
        }
        try { localStorage.setItem(key, JSON.stringify(settings)); } catch { /* optional cache */ }
        return { ...current, library_settings: { ...current?.library_settings, [scope]: settings } };
      });
    },
    onSettled: () => {
      if (client.isMutating({ mutationKey: ["library-settings", scope] }) === 1) void client.invalidateQueries({ queryKey: ["preferences"] });
    },
  });
  const saved = preferences.data?.library_settings?.[scope] || readSaved(key);
  const settings: LibrarySettings = {
    sort_by: defaultSort,
    sort_dir: defaultSort === "title" || defaultSort === "status" ? "asc" : "desc",
    view_mode: preferences.data?.default_library_view || "grid",
    card_size: preferences.data?.card_size || "medium",
    ...saved,
  };
  return { settings, setSettings: mutation.mutate, error: mutation.error, isReady: !preferences.isLoading || preferences.fetchStatus === "paused" || !navigator.onLine || Object.keys(saved).length > 0 };
}
