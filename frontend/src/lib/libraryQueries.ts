import { QueryClient } from "@tanstack/react-query";

const libraryRoots = new Set([
  "library", "item", "dashboard", "read-series", "read-continue", "watch-all-media",
  "watch-queue", "jf-library-view", "recently-added", "recently-watched",
  "collection", "collections", "activity", "activity-recent", "calendar",
]);

export function isLibraryQuery(key: readonly unknown[]) {
  return typeof key[0] === "string" && (libraryRoots.has(key[0]) || key[0].startsWith("analytics"));
}

export function invalidateLibraryViews(client: QueryClient) {
  return client.invalidateQueries({ predicate: query => isLibraryQuery(query.queryKey) });
}
