import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { LayoutGrid, List, Rows3, Plus, Search } from "lucide-react";
import { apiFetch } from "../lib/api";
import { MediaCard, LibraryItemSummary } from "../components/MediaCard";

interface LibraryPageProps {
  title: string;
  mediaType?: string;
  statusFilter?: string;
  favoriteOnly?: boolean;
  defaultMediaTypeForCreate?: string;
}

export const LibraryPage: React.FC<LibraryPageProps> = ({
  title,
  mediaType,
  statusFilter,
  favoriteOnly,
  defaultMediaTypeForCreate = "game",
}) => {
  const qc = useQueryClient();
  const [viewMode, setViewMode] = useState<"grid" | "list" | "compact">("grid");
  const [cardSize, setCardSize] = useState<"small" | "medium" | "large">("medium");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("title");
  const [showAdd, setShowAdd] = useState(false);

  // Add item modal state
  const [newTitle, setNewTitle] = useState("");
  const [newType, setNewType] = useState(defaultMediaTypeForCreate);
  const [newStatus, setNewStatus] = useState("not_played");
  const [newHours, setNewHours] = useState("0");

  const params = new URLSearchParams();
  if (mediaType) params.set("media_type", mediaType);
  if (statusFilter) params.set("status", statusFilter);
  if (favoriteOnly) params.set("favorite", "true");
  if (search.trim()) params.set("search", search.trim());
  params.set("sort_by", sortBy);
  params.set("sort_dir", sortBy === "title" ? "asc" : "desc");

  const { data, isLoading } = useQuery({
    queryKey: ["library", mediaType, statusFilter, favoriteOnly, search, sortBy],
    queryFn: () => apiFetch<{ total: number; items: LibraryItemSummary[] }>(`/library?${params.toString()}`),
  });

  const handleQuickAction = async (item: LibraryItemSummary, action: "favorite" | "complete" | "archive") => {
    const body: Record<string, any> = {};
    if (action === "favorite") body.is_favorite = !item.is_favorite;
    if (action === "complete") body.status = "completed";
    if (action === "archive") body.is_archived = true;
    await apiFetch(`/library/${item.id}`, { method: "PATCH", body: JSON.stringify(body) });
    qc.invalidateQueries({ queryKey: ["library"] });
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/library", {
      method: "POST",
      body: JSON.stringify({
        media_type: newType,
        title: newTitle,
        status: newStatus,
        initial_playtime_seconds: Math.round((parseFloat(newHours) || 0) * 3600),
      }),
    });
    setNewTitle("");
    setNewHours("0");
    setShowAdd(false);
    qc.invalidateQueries({ queryKey: ["library"] });
  };

  const gridCols =
    cardSize === "small"
      ? "grid-cols-2 sm:grid-cols-4 md:grid-cols-6 lg:grid-cols-7"
      : cardSize === "large"
      ? "grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4"
      : "grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6";

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">{title}</h1>
          <p className="text-xs text-zinc-400">{data?.total ?? 0} items</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5">
            <Search className="h-3.5 w-3.5 text-zinc-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter..."
              className="w-36 bg-transparent text-xs text-white focus:outline-none"
            />
          </div>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200 focus:outline-none"
          >
            <option value="title">Sort: Title</option>
            <option value="playtime">Sort: Playtime</option>
            <option value="rating">Sort: Rating</option>
            <option value="release_date">Sort: Release Date</option>
          </select>

          <div className="flex rounded-lg border border-zinc-800 bg-zinc-900 p-0.5">
            <button onClick={() => setViewMode("grid")} className={`rounded p-1.5 ${viewMode === "grid" ? "bg-zinc-800 text-white" : "text-zinc-500"}`} title="Grid View">
              <LayoutGrid className="h-3.5 w-3.5" />
            </button>
            <button onClick={() => setViewMode("list")} className={`rounded p-1.5 ${viewMode === "list" ? "bg-zinc-800 text-white" : "text-zinc-500"}`} title="List View">
              <List className="h-3.5 w-3.5" />
            </button>
            <button onClick={() => setViewMode("compact")} className={`rounded p-1.5 ${viewMode === "compact" ? "bg-zinc-800 text-white" : "text-zinc-500"}`} title="Compact View">
              <Rows3 className="h-3.5 w-3.5" />
            </button>
          </div>

          {viewMode === "grid" && (
            <select
              value={cardSize}
              onChange={(e) => setCardSize(e.target.value as any)}
              className="rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1.5 text-xs text-zinc-300 focus:outline-none"
            >
              <option value="small">Small Cards</option>
              <option value="medium">Medium Cards</option>
              <option value="large">Large Cards</option>
            </select>
          )}

          <button
            onClick={() => setShowAdd(true)}
            className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Item
          </button>
        </div>
      </div>

      {isLoading ? (
        <div className={`grid gap-4 ${gridCols}`}>
          {Array.from({ length: 8 }).map((_, idx) => (
            <div key={idx} className="aspect-[2/3] animate-pulse rounded-xl bg-zinc-900 border border-zinc-800" />
          ))}
        </div>
      ) : data && data.items.length > 0 ? (
        viewMode === "grid" ? (
          <div className={`grid gap-4 ${gridCols}`}>
            {data.items.map((item) => (
              <MediaCard key={item.id} item={item} viewMode="grid" cardSize={cardSize} onQuickAction={handleQuickAction} />
            ))}
          </div>
        ) : (
          <div className="space-y-2">
            {data.items.map((item) => (
              <MediaCard key={item.id} item={item} viewMode={viewMode} onQuickAction={handleQuickAction} />
            ))}
          </div>
        )
      ) : (
        <div className="rounded-2xl border border-dashed border-zinc-800 p-12 text-center text-sm text-zinc-500">
          No items match this view. Click "Add Item" to create one manually.
        </div>
      )}

      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <form onSubmit={handleCreate} className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <h2 className="text-lg font-semibold text-white">Add Library Item</h2>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Title</label>
              <input required value={newTitle} onChange={(e) => setNewTitle(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Media Type</label>
                <select value={newType} onChange={(e) => setNewType(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white">
                  <option value="game">PC Game</option>
                  <option value="movie">Movie</option>
                  <option value="tv_show">TV Show</option>
                  <option value="anime">Anime</option>
                  <option value="manga">Manga</option>
                  <option value="comic">Comic</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Status</label>
                <select value={newStatus} onChange={(e) => setNewStatus(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white">
                  <option value="not_played">Not Started</option>
                  <option value="playing">Playing</option>
                  <option value="reading">Reading</option>
                  <option value="watching">Watching</option>
                  <option value="completed">Completed</option>
                  <option value="backlog">Backlog</option>
                  <option value="wishlist">Wishlist</option>
                </select>
              </div>
            </div>
            {newType === "game" && (
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Initial Historical Playtime (Hours)</label>
                <input type="number" step="0.5" min="0" value={newHours} onChange={(e) => setNewHours(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" />
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setShowAdd(false)} className="rounded-lg px-4 py-2 text-xs text-zinc-400 hover:bg-zinc-900">
                Cancel
              </button>
              <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500">
                Save Item
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
