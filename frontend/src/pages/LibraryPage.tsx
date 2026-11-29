import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { LayoutGrid, List, Rows3, Plus, Search, Archive, CheckSquare } from "lucide-react";
import { apiFetch } from "../lib/api";
import { MediaCard, LibraryItemSummary } from "../components/MediaCard";
import { NexusSelect } from "../components/NexusSelect";

interface LibraryPageProps {
  title: string;
  mediaType?: string;
  providerLibraryId?: string;
  statusFilter?: string;
  favoriteOnly?: boolean;
  playedOnly?: boolean;
  defaultSortBy?: string;
  defaultMediaTypeForCreate?: string;
}

export const LibraryPage: React.FC<LibraryPageProps> = ({
  title,
  mediaType,
  providerLibraryId,
  statusFilter,
  favoriteOnly,
  playedOnly = false,
  defaultSortBy = "title",
  defaultMediaTypeForCreate = "game",
}) => {
  const qc = useQueryClient();
  const [viewMode, setViewMode] = useState<"grid" | "list" | "compact">("grid");
  const [cardSize, setCardSize] = useState<"small" | "medium" | "large">("medium");
  const [search, setSearch] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [sortBy, setSortBy] = useState(defaultSortBy);
  const [archivedOnly, setArchivedOnly] = useState(false);
  const [showAdd, setShowAdd] = useState(false);
  const [selectMode, setSelectMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkStatus, setBulkStatus] = useState("unspecified");

  const [newTitle, setNewTitle] = useState("");
  const [newType, setNewType] = useState(defaultMediaTypeForCreate);
  const [newSource, setNewSource] = useState("manual");
  const [newStatus, setNewStatus] = useState("not_played");
  const [newHours, setNewHours] = useState("0");

  const params = new URLSearchParams();
  if (sourceFilter) params.set("source", sourceFilter);
  if (mediaType) params.set("media_type", mediaType);
  if (providerLibraryId) params.set("provider_library_id", providerLibraryId);
  if (statusFilter) params.set("status", statusFilter);
  if (favoriteOnly) params.set("favorite", "true");
  if (playedOnly) params.set("played_only", "true");
  if (archivedOnly) params.set("archived_only", "true");
  if (search.trim()) params.set("search", search.trim());
  params.set("sort_by", sortBy);
  params.set("sort_dir", sortBy === "title" || sortBy === "status" ? "asc" : "desc");

  const { data, isLoading } = useQuery({
    queryKey: ["library", sourceFilter, mediaType, providerLibraryId, statusFilter, favoriteOnly, playedOnly, archivedOnly, search, sortBy],
    queryFn: () => apiFetch<{ total: number; items: LibraryItemSummary[] }>(`/library?${params.toString()}`),
  });

  const handleQuickAction = async (item: LibraryItemSummary, action: "favorite" | "complete" | "archive" | "restore") => {
    const body: Record<string, any> = {};
    if (action === "favorite") body.is_favorite = !item.is_favorite;
    if (action === "complete") body.status = "completed";
    if (action === "archive") body.is_archived = true;
    if (action === "restore") body.is_archived = false;
    await apiFetch(`/library/${item.id}`, { method: "PATCH", body: JSON.stringify(body) });
    qc.invalidateQueries({ queryKey: ["library"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const toggleSelectId = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleBulkStatusApply = async () => {
    if (selectedIds.length === 0) return;
    await apiFetch("/library/bulk-update", {
      method: "POST",
      body: JSON.stringify({ item_ids: selectedIds, status: bulkStatus }),
    });
    setSelectedIds([]);
    setSelectMode(false);
    qc.invalidateQueries({ queryKey: ["library"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/library", {
      method: "POST",
      body: JSON.stringify({
        media_type: newType,
        title: newTitle,
        source: newSource,
        status: newStatus,
        initial_playtime_seconds: Math.round((parseFloat(newHours) || 0) * 3600),
      }),
    });
    setNewTitle("");
    setNewHours("0");
    setShowAdd(false);
    qc.invalidateQueries({ queryKey: ["library"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const gridCols =
    cardSize === "small"
      ? "grid-cols-3 sm:grid-cols-4 md:grid-cols-6 lg:grid-cols-7 gap-2.5 sm:gap-3"
      : cardSize === "large"
      ? "grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4"
      : "grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3 sm:gap-4";

  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">{title}</h1>
          <p className="text-xs text-zinc-400">{data?.total ?? 0} items</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex min-h-[38px] items-center gap-2 rounded-xl border border-white/10 bg-[#14141c] px-3 py-1.5">
            <Search className="h-3.5 w-3.5 text-zinc-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter..."
              className="w-32 sm:w-36 bg-transparent text-xs text-white focus:outline-none"
            />
          </div>

          {mediaType === "game" && (
            <NexusSelect
              label="Game Source"
              value={sourceFilter}
              onChange={setSourceFilter}
              options={[
                { value: "", label: "All sources" },
                { value: "steam", label: "Steam" },
                { value: "epic", label: "Epic Games" },
                { value: "standalone", label: "Standalone" },
                { value: "manual", label: "Manual" },
              ]}
            />
          )}
          <NexusSelect
            label="Sort Games By"
            value={sortBy}
            onChange={setSortBy}
            options={[
              { value: "title", label: "Sort: Title" },
              { value: "playtime", label: "Sort: Playtime" },
              { value: "last_played", label: "Sort: Last Played" },
              { value: "rating", label: "Sort: Rating" },
              { value: "release_date", label: "Sort: Release Date" },
              { value: "status", label: "Sort: Status" },
            ]}
          />

          <button
            onClick={() => {
              setSelectMode((v) => !v);
              setSelectedIds([]);
            }}
            className={`flex min-h-[38px] items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
              selectMode ? "border-indigo-500/40 bg-indigo-500/15 text-indigo-300" : "border-white/10 bg-[#14141c] text-zinc-300 hover:border-white/20"
            }`}
            title="Select multiple items for bulk status updates"
          >
            <CheckSquare className="h-3.5 w-3.5" /> Select
          </button>

          <button
            onClick={() => setArchivedOnly((v) => !v)}
            className={`flex min-h-[38px] items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
              archivedOnly ? "border-amber-500/40 bg-amber-500/15 text-amber-300" : "border-white/10 bg-[#14141c] text-zinc-300 hover:border-white/20"
            }`}
            title="View and restore archived items"
          >
            <Archive className="h-3.5 w-3.5" /> Archived
          </button>

          <div className="flex min-h-[38px] items-center rounded-xl border border-white/10 bg-[#14141c] p-0.5">
            <button onClick={() => setViewMode("grid")} className={`rounded-lg p-1.5 ${viewMode === "grid" ? "bg-white/10 text-white" : "text-zinc-500"}`} title="Grid View">
              <LayoutGrid className="h-3.5 w-3.5" />
            </button>
            <button onClick={() => setViewMode("list")} className={`rounded-lg p-1.5 ${viewMode === "list" ? "bg-white/10 text-white" : "text-zinc-500"}`} title="List View">
              <List className="h-3.5 w-3.5" />
            </button>
            <button onClick={() => setViewMode("compact")} className={`rounded-lg p-1.5 ${viewMode === "compact" ? "bg-white/10 text-white" : "text-zinc-500"}`} title="Compact View">
              <Rows3 className="h-3.5 w-3.5" />
            </button>
          </div>

          {viewMode === "grid" && (
            <NexusSelect
              label="Card Size"
              value={cardSize}
              onChange={(v) => setCardSize(v as any)}
              options={[
                { value: "small", label: "Small Cards" },
                { value: "medium", label: "Medium Cards" },
                { value: "large", label: "Large Cards" },
              ]}
            />
          )}

          <button
            onClick={() => setShowAdd(true)}
            className="flex min-h-[38px] items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-lg shadow-indigo-600/25 hover:bg-indigo-500"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Item
          </button>
        </div>
      </div>

      {selectMode && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-indigo-500/30 bg-indigo-950/30 px-4 py-2.5 text-xs">
          <div className="flex items-center gap-3 text-indigo-200">
            <span>{selectedIds.length} selected</span>
            {data?.items && (
              <button
                type="button"
                onClick={() => setSelectedIds(selectedIds.length === data.items.length ? [] : data.items.map((i) => i.id))}
                className="underline hover:text-white"
              >
                {selectedIds.length === data.items.length ? "Clear All" : "Select All"}
              </button>
            )}
          </div>
          <div className="flex items-center gap-2">
            <select
              value={bulkStatus}
              onChange={(e) => setBulkStatus(e.target.value)}
              className="rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-xs text-white"
            >
              <option value="unspecified">Unspecified</option>
              <option value="playing">Playing</option>
              <option value="completed">Completed</option>
              <option value="100_completed">100% Completed</option>
              <option value="on_hold">On Hold</option>
              <option value="dropped">Dropped</option>
              <option value="backlog">Backlog</option>
              <option value="not_played">Not Played</option>
            </select>
            <button
              type="button"
              disabled={selectedIds.length === 0}
              onClick={handleBulkStatusApply}
              className="rounded-lg bg-indigo-600 px-3 py-1 font-medium text-white hover:bg-indigo-500 disabled:opacity-40"
            >
              Apply Status
            </button>
          </div>
        </div>
      )}

      {isLoading ? (
        <div className={`grid ${gridCols}`}>
          {Array.from({ length: 8 }).map((_, idx) => (
            <div key={idx} className="aspect-[2/3] animate-pulse rounded-xl bg-zinc-900 border border-zinc-800" />
          ))}
        </div>
      ) : data && data.items.length > 0 ? (
        viewMode === "grid" ? (
          <div className={`grid ${gridCols}`}>
            {data.items.map((item) => (
              <div key={item.id} className="relative min-w-0">
                {selectMode && (
                  <button
                    type="button"
                    onClick={() => toggleSelectId(item.id)}
                    className={`absolute left-1.5 top-1.5 sm:left-2 sm:top-2 z-20 flex h-6 w-6 items-center justify-center rounded-md border text-xs font-bold touch-manipulation ${
                      selectedIds.includes(item.id)
                        ? "border-indigo-400 bg-indigo-600 text-white"
                        : "border-zinc-500 bg-black/70 text-transparent"
                    }`}
                  >
                    ✓
                  </button>
                )}
                <MediaCard item={item} viewMode="grid" cardSize={cardSize} onQuickAction={handleQuickAction} />
              </div>
            ))}
          </div>
        ) : (
          <div className="space-y-2">
            {data.items.map((item) => (
              <div key={item.id} className="flex items-center gap-2">
                {selectMode && (
                  <input
                    type="checkbox"
                    checked={selectedIds.includes(item.id)}
                    onChange={() => toggleSelectId(item.id)}
                    className="h-4 w-4 accent-indigo-600"
                  />
                )}
                <div className="flex-1 min-w-0">
                  <MediaCard item={item} viewMode={viewMode} onQuickAction={handleQuickAction} />
                </div>
              </div>
            ))}
          </div>
        )
      ) : (
        <div className="rounded-2xl border border-dashed border-zinc-800 p-12 text-center text-sm text-zinc-500">
          {favoriteOnly
            ? "No favorites added yet. Click the heart icon on any card to favorite it."
            : archivedOnly
            ? "No archived items."
            : "This library is empty. Add an item manually or connect a provider in Integrations."}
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
                <label className="mb-1 block text-xs text-zinc-400">Source</label>
                <select value={newSource} onChange={(e) => setNewSource(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white">
                  <option value="manual">Manual</option>
                  <option value="steam">Steam</option>
                  <option value="epic">Epic Games</option>
                  <option value="standalone">Standalone PC</option>
                  <option value="drm_free">DRM-Free</option>
                  <option value="custom">Custom PC Source</option>
                </select>
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Status</label>
              <select value={newStatus} onChange={(e) => setNewStatus(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white">
                <option value="not_played">Not Played / Not Started</option>
                <option value="playing">Playing</option>
                <option value="replaying">Replaying</option>
                <option value="reading">Reading</option>
                <option value="watching">Watching</option>
                <option value="completed">Completed</option>
                <option value="100_completed">100% Completed</option>
                <option value="on_hold">On Hold</option>
                <option value="dropped">Dropped</option>
                <option value="backlog">Backlog</option>
                <option value="wishlist">Wishlist</option>
              </select>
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
