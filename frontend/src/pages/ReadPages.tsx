import { ArtworkBackground } from "../components/ArtworkBackground";
import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  ExternalLink,
  Heart,
  LayoutGrid,
  List,
  Play,
  Plus,
  Search,
  Star,
  Bookmark,
  Check,
} from "lucide-react";
import { apiFetch } from "../lib/api";
import { formatDate, getCoverGradient } from "../lib/format";
import { resolveMediaUrl } from "../lib/serverConfig";
import { LibraryCategoryNav } from "../components/LibraryCategoryNav";
import { useFavorite } from "../lib/useFavorite";
import { invalidateLibraryViews } from "../lib/libraryQueries";
import { useDebouncedValue } from "../lib/useDebouncedValue";

interface ReadingSeriesItem {
  id: string;
  title: string;
  media_type: string;
  status: string;
  reading_status: string;
  in_reading_list: boolean;
  publication_status?: string | null;
  is_favorite: boolean;
  rating?: number | null;
  genres: string[];
  author?: string | null;
  artist?: string | null;
  publisher?: string | null;
  cover_url?: string | null;
  provider_library_id?: string | null;
  library_name: string;
  total_books: number;
  completed_books: number;
  in_progress_books: number;
  unread_books: number;
  total_pages: number;
  completion_percent: number;
  last_read_at?: string | null;
  date_created_provider?: string | null;
}

export const AllBooksPage: React.FC<{
  title?: string;
  category?: "all" | "reading" | "completed" | "unread" | "plan_to_read" | "recent" | "added";
  fixedFavorite?: boolean;
}> = ({ title = "All Books", category = "all", fixedFavorite = false }) => {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const favorite = useFavorite();

  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search);
  const [libraryFilter, setLibraryFilter] = useState("");
  const [mediaTypeFilter, setMediaTypeFilter] = useState("");
  const [genreFilter, setGenreFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [favoriteFilter, setFavoriteOnly] = useState(false);
  const favoriteOnly = fixedFavorite || favoriteFilter;
  const [sortBy, setSortBy] = useState(
    category === "recent" ? "last_read" : category === "added" ? "recently_added" : "title"
  );
  const [page, setPage] = useState(0);
  const pageSize = 48;
  useEffect(() => {
    setPage(0);
    setSortBy(category === "recent" ? "last_read" : category === "added" ? "recently_added" : "title");
  }, [category]);

  const { data: komgaLibs } = useQuery({
    queryKey: ["read-libraries"],
    queryFn: () => apiFetch<Array<{ id: string; name: string }>>("/read/libraries"),
  });

  const params = new URLSearchParams();
  params.set("category", category);
  if (libraryFilter) params.set("provider_library_id", libraryFilter);
  if (mediaTypeFilter) params.set("media_type", mediaTypeFilter);
  if (genreFilter) params.set("genre", genreFilter);
  if (statusFilter) params.set("status", statusFilter);
  if (favoriteOnly) params.set("favorite", "true");
  if (debouncedSearch.trim()) params.set("search", debouncedSearch.trim());
  params.set("sort_by", sortBy);
  params.set("sort_dir", sortBy === "title" ? "asc" : "desc");
  params.set("limit", String(pageSize));
  params.set("offset", String(page * pageSize));

  const { data, isLoading, isError, refetch } = useQuery({
    meta: { favoritesOnly: favoriteOnly },
    queryKey: [
      "read-series",
      category,
      libraryFilter,
      mediaTypeFilter,
      genreFilter,
      statusFilter,
      favoriteOnly,
      debouncedSearch,
      sortBy,
      page,
    ],
    queryFn: ({ signal }) => apiFetch<{ total: number; items: ReadingSeriesItem[]; genres: string[] }>(`/read/series?${params.toString()}`, { signal }),
  });

  const allGenres = data?.genres || [];

  const toggleFavorite = async (e: React.MouseEvent, it: ReadingSeriesItem) => {
    e.stopPropagation();
    favorite.toggleFavorite(it);
  };

  const toggleReadingList = async (e: React.MouseEvent, it: ReadingSeriesItem) => {
    e.stopPropagation();
    const inList = it.in_reading_list;
    await apiFetch(`/read/series/${it.id}/reading-list`, {
      method: "POST",
      body: JSON.stringify({ in_reading_list: !inList }),
    });
    void invalidateLibraryViews(qc);
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / pageSize)) : 1;

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <LibraryCategoryNav category="read" />
      {favorite.error && <p role="alert" className="text-sm text-rose-300">Could not save favorite: {favorite.error.message}</p>}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">{title}</h1>
          <p className="text-xs text-zinc-400">
            {data ? `${data.total} series` : "Loading Komga reading library..."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5">
            <Search className="h-3.5 w-3.5 text-zinc-500" />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(0);
              }}
              placeholder="Search series..."
              className="w-36 bg-transparent text-xs text-white focus:outline-none"
            />
          </div>

          <select
            value={libraryFilter}
            onChange={(e) => {
              setLibraryFilter(e.target.value);
              setPage(0);
            }}
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200"
          >
            <option value="">All Komga Libraries</option>
            {(komgaLibs || []).map((l) => (
              <option key={l.id} value={l.id}>{l.name}</option>
            ))}
          </select>

          <select
            value={mediaTypeFilter}
            onChange={(e) => {
              setMediaTypeFilter(e.target.value);
              setPage(0);
            }}
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200"
          >
            <option value="">All Formats</option>
            <option value="manga">Manga</option>
            <option value="comic">Comics</option>
          </select>

          {allGenres.length > 0 && (
            <select
              value={genreFilter}
              onChange={(e) => {
                setGenreFilter(e.target.value);
                setPage(0);
              }}
              className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200"
            >
              <option value="">All Genres</option>
              {allGenres.map((g) => (
                <option key={g} value={g}>{g}</option>
              ))}
            </select>
          )}

          {category === "all" && (
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(0);
              }}
              className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200"
            >
              <option value="">All Statuses</option>
              <option value="reading">Reading</option>
              <option value="completed">Completed</option>
              <option value="plan_to_read">Reading List</option>
              <option value="on_hold">On Hold</option>
              <option value="dropped">Dropped</option>
            </select>
          )}

          <button
            type="button"
            onClick={() => {
              setFavoriteOnly((v) => !v);
              setPage(0);
            }}
            disabled={fixedFavorite}
            className={`flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs ${
              favoriteOnly ? "border-rose-500/40 bg-rose-500/15 text-rose-300" : "border-zinc-800 bg-zinc-900 text-zinc-400"
            }`}
          >
            <Heart className={`h-3.5 w-3.5 ${favoriteOnly ? "fill-rose-400" : ""}`} /> Favorites
          </button>

          <select
            value={sortBy}
            onChange={(e) => { setSortBy(e.target.value); setPage(0); }}
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200"
          >
            <option value="title">Sort: Alphabetical</option>
            <option value="last_read">Sort: Recently Read</option>
            <option value="recently_added">Sort: Recently Added</option>
            <option value="progress">Sort: Reading Progress</option>
            <option value="rating">Sort: Personal Rating</option>
            <option value="total_books">Sort: Books Count</option>
          </select>

          <div className="flex rounded-lg border border-zinc-800 bg-zinc-900 p-0.5">
            <button
              type="button"
              onClick={() => setViewMode("grid")}
              className={`rounded p-1.5 ${viewMode === "grid" ? "bg-zinc-800 text-white" : "text-zinc-500"}`}
            >
              <LayoutGrid className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setViewMode("list")}
              className={`rounded p-1.5 ${viewMode === "list" ? "bg-zinc-800 text-white" : "text-zinc-500"}`}
            >
              <List className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>

      {isError ? (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center text-xs text-rose-200 space-y-2">
          <p>Could not load reading series.</p>
          <button onClick={() => refetch()} className="rounded-lg bg-rose-600 px-3 py-1.5 text-white font-medium">
            Retry
          </button>
        </div>
      ) : isLoading ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4">
          {Array.from({ length: 12 }).map((_, i) => (
            <div key={i} className="aspect-[2/3] animate-pulse rounded-xl bg-zinc-900 border border-zinc-800" />
          ))}
        </div>
      ) : data && data.items.length > 0 ? (
        viewMode === "grid" ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4">
            {data.items.map((it) => (
              <div
                key={it.id}
                onClick={() => navigate(`/item/${it.id}`)}
                className="group cursor-pointer overflow-hidden rounded-xl border border-zinc-800/80 bg-[#111115] transition hover:-translate-y-0.5 hover:border-zinc-600/80"
              >
                <ArtworkBackground
                  className="relative aspect-[2/3] w-full bg-cover bg-center flex flex-col justify-between p-2.5"
                  src={it.cover_url} title={it.title}
                >
                  <div className="flex items-start justify-between gap-1">
                    <span className="rounded bg-black/70 px-1.5 py-0.5 text-[10px] font-medium text-zinc-200 backdrop-blur-sm truncate max-w-[70%]">
                      {it.library_name}
                    </span>
                    <button
                      type="button"
                      onClick={(e) => toggleFavorite(e, it)}
                      className="rounded-full bg-black/65 p-1.5 backdrop-blur-sm hover:bg-black/85"
                    >
                      <Heart className={`h-3.5 w-3.5 ${it.is_favorite ? "fill-rose-500 text-rose-500" : "text-zinc-300"}`} />
                    </button>
                  </div>

                  {!it.cover_url && (
                    <div className="my-auto text-center px-2">
                      <BookOpen className="mx-auto mb-1.5 h-6 w-6 text-white/30" />
                      <div className="text-xs font-semibold text-white/90 line-clamp-3">{it.title}</div>
                    </div>
                  )}

                  <div className="space-y-1">
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="rounded bg-black/75 px-1.5 py-0.5 text-zinc-200">
                        {it.completed_books}/{it.total_books} books
                      </span>
                      {it.rating != null && (
                        <span className="flex items-center gap-0.5 rounded bg-black/75 px-1.5 py-0.5 text-amber-400 font-medium">
                          <Star className="h-2.5 w-2.5 fill-amber-400" /> {it.rating.toFixed(1)}
                        </span>
                      )}
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-black/70">
                      <div
                        className="h-full bg-amber-500 transition-all"
                        style={{ width: `${Math.min(100, it.completion_percent)}%` }}
                      />
                    </div>
                  </div>
                </ArtworkBackground>

                <div className="p-2.5 space-y-1">
                  <div className="truncate text-xs font-semibold text-zinc-100 group-hover:text-white">{it.title}</div>
                  <div className="flex items-center justify-between text-[10px] text-zinc-400">
                    <span className="capitalize">{it.reading_status.replace(/_/g, " ")}</span>
                    <button
                      type="button"
                      onClick={(e) => toggleReadingList(e, it)}
                      title={it.in_reading_list ? "Remove from Reading List" : "Add to Reading List"}
                      className="rounded p-0.5 hover:bg-zinc-800 text-zinc-400 hover:text-amber-300"
                    >
                      {it.in_reading_list ? <Check className="h-3 w-3 text-amber-400" /> : <Plus className="h-3 w-3" />}
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="space-y-2">
            {data.items.map((it) => (
              <div
                key={it.id}
                onClick={() => navigate(`/item/${it.id}`)}
                className="flex cursor-pointer items-center justify-between gap-4 rounded-xl border border-zinc-800/80 bg-[#111115] px-3.5 py-2.5 hover:border-zinc-700"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <ArtworkBackground
                    className="h-12 w-9 shrink-0 rounded bg-cover bg-center border border-zinc-800"
                    src={it.cover_url} title={it.title}
                  />
                  <div className="min-w-0">
                    <div className="truncate text-sm font-semibold text-white">{it.title}</div>
                    <div className="text-xs text-zinc-400 truncate">
                      {it.library_name} · {it.completed_books}/{it.total_books} books ({it.completion_percent}%) ·{" "}
                      <span className="capitalize">{it.reading_status.replace(/_/g, " ")}</span>
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-3 shrink-0 text-xs">
                  {it.rating != null && (
                    <span className="flex items-center gap-1 text-amber-400 font-medium">
                      <Star className="h-3.5 w-3.5 fill-amber-400" /> {it.rating.toFixed(1)}
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={(e) => toggleReadingList(e, it)}
                    className="rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-[11px] text-zinc-300 hover:bg-zinc-800"
                  >
                    {it.in_reading_list ? "In List" : "+ List"}
                  </button>
                  <button type="button" onClick={(e) => toggleFavorite(e, it)} className="p-1">
                    <Heart className={`h-4 w-4 ${it.is_favorite ? "fill-rose-500 text-rose-500" : "text-zinc-500"}`} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )
      ) : (
        <div className="rounded-2xl border border-dashed border-zinc-800 p-12 text-center text-sm text-zinc-500">
          No reading series match your current filters.
        </div>
      )}

      {data && data.total > pageSize && (
        <div className="flex items-center justify-between pt-2 text-xs text-zinc-400">
          <span>
            Page {page + 1} of {totalPages}
          </span>
          <div className="flex gap-2">
            <button
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              disabled={page + 1 >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export const ContinueReadingPage: React.FC = () => {
  const navigate = useNavigate();
  const { data: items, isLoading, isError, refetch } = useQuery({
    queryKey: ["read-continue"],
    queryFn: () => apiFetch<any[]>("/read/continue?limit=36"),
  });

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white">Continue Reading</h1>
        <p className="text-xs text-zinc-400">Partially read volumes and next unread books from your Komga progress.</p>
      </div>

      {isError ? (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center text-xs text-rose-200 space-y-2">
          <p>Could not load Continue Reading progress.</p>
          <button onClick={() => refetch()} className="rounded-lg bg-rose-600 px-3 py-1.5 text-white">Retry</button>
        </div>
      ) : isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-36 animate-pulse rounded-2xl bg-zinc-900 border border-zinc-800" />
          ))}
        </div>
      ) : items && items.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {items.map((it) => (
            <div
              key={`${it.series_id}-${it.book_id}`}
              className="flex gap-4 rounded-2xl border border-zinc-800/80 bg-[#111115] p-4 hover:border-zinc-700"
            >
              <ArtworkBackground
                onClick={() => navigate(`/item/${it.series_id}`)}
                className="h-32 w-22 shrink-0 cursor-pointer rounded-xl bg-cover bg-center border border-zinc-800"
                src={it.cover_url} title={it.series_title} style={{ width: "88px" }}
              />
              <div className="flex flex-1 flex-col justify-between min-w-0">
                <div>
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                        it.is_partially_read
                          ? "bg-amber-500/15 text-amber-300"
                          : "bg-indigo-500/15 text-indigo-300"
                      }`}
                    >
                      {it.is_partially_read ? "In Progress" : "Next Unread"}
                    </span>
                    <span className="text-[11px] text-zinc-500">
                      {it.completed_books}/{it.total_books} books
                    </span>
                  </div>
                  <div
                    onClick={() => navigate(`/item/${it.series_id}`)}
                    className="mt-1 cursor-pointer truncate text-sm font-semibold text-white hover:text-indigo-300"
                  >
                    {it.series_title}
                  </div>
                  <div className="truncate text-xs text-zinc-300">{it.book_title}</div>
                  <div className="mt-1 text-[11px] text-zinc-400">
                    {it.current_page > 0 ? `Page ${it.current_page} / ${it.total_pages || "?"}` : `${it.total_pages || 0} pages`}
                    {it.completion_percent > 0 ? ` · ${it.completion_percent}%` : ""}
                    {it.last_read_at ? ` · ${formatDate(it.last_read_at)}` : ""}
                  </div>
                </div>

                <div className="space-y-2 pt-2">
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
                    <div className="h-full bg-amber-500" style={{ width: `${Math.min(100, it.completion_percent)}%` }} />
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => it.reader_url ? window.open(it.reader_url, "_blank", "noopener,noreferrer") : navigate(`/item/${it.series_id}`)}
                      className="flex items-center gap-1 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500"
                    >
                      <Play className="h-3 w-3 fill-white" /> Continue Reading
                    </button>
                    {it.external_url && <a href={it.external_url} target="_blank" rel="noreferrer" className="text-xs text-indigo-300">Open in Komga</a>}
                    {it.next_unread_book && it.is_partially_read && (
                      <span className="truncate text-[11px] text-zinc-500">
                        Next: {it.next_unread_book.title}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed border-zinc-800 p-12 text-center text-sm text-zinc-500">
          No books in progress right now. Start reading a series in Komga or mark a volume in Nexus.
        </div>
      )}
    </div>
  );
};
