import { ArtworkBackground } from "../components/ArtworkBackground";
import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { RefreshCw, ExternalLink, Play, Pause, Radio, Search, LayoutGrid, List, Star, Heart, Bookmark } from "lucide-react";
import { apiFetch } from "../lib/api";
import { formatDurationFull, formatDate, getCoverGradient, mediaTypeLabel } from "../lib/format";
import { LibraryCategoryNav } from "../components/LibraryCategoryNav";
import { useFavorite } from "../lib/useFavorite";
import { useDebouncedValue } from "../lib/useDebouncedValue";

export const WatchAllMediaPage: React.FC<{
  title: string;
  fixedWatchedStatus?: string;
  fixedWatchlist?: boolean;
  fixedFavorite?: boolean;
}> = ({ title, fixedWatchedStatus, fixedWatchlist, fixedFavorite = false }) => {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const favorite = useFavorite();
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search);
  const [mediaType, setMediaType] = useState("");
  const [watchedStatus, setWatchedStatus] = useState(fixedWatchedStatus || "");
  const [sortBy, setSortBy] = useState("title");
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");

  const params = new URLSearchParams();
  if (debouncedSearch.trim()) params.set("search", debouncedSearch.trim());
  if (mediaType) params.set("media_type", mediaType);
  if (fixedWatchedStatus || watchedStatus) params.set("watched_status", fixedWatchedStatus || watchedStatus);
  if (fixedWatchlist) params.set("in_watchlist", "true");
  if (fixedFavorite) params.set("favorite", "true");
  params.set("sort_by", sortBy);
  params.set("sort_dir", sortBy === "title" ? "asc" : "desc");

  const { data, isLoading } = useQuery({
    meta: { favoritesOnly: fixedFavorite },
    queryKey: ["watch-all-media", title, debouncedSearch, mediaType, fixedWatchedStatus, watchedStatus, fixedWatchlist, sortBy, fixedFavorite],
    queryFn: ({ signal }) => apiFetch<{ total: number; items: any[] }>(`/watch/all-media?${params.toString()}`, { signal }),
  });

  const toggleFav = async (e: React.MouseEvent, item: any) => {
    e.stopPropagation();
    favorite.toggleFavorite(item);
  };

  const toggleWatchlist = async (e: React.MouseEvent, item: any) => {
    e.stopPropagation();
    await apiFetch(`/watch/${item.id}/watchlist`, { method: "PUT" });
    qc.invalidateQueries({ queryKey: ["watch-all-media"] });
  };

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <LibraryCategoryNav category="watch" />
      {favorite.error && <p role="alert" className="text-sm text-rose-300">Could not save favorite: {favorite.error.message}</p>}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">{title}</h1>
          <p className="text-xs text-zinc-400">{data?.total ?? 0} titles</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5">
            <Search className="h-3.5 w-3.5 text-zinc-500" />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search..." className="w-36 bg-transparent text-xs text-white focus:outline-none" />
          </div>
          <select value={mediaType} onChange={(e) => setMediaType(e.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200">
            <option value="">All Types</option>
            <option value="movie">Movies</option>
            <option value="tv_show">TV Shows</option>
            <option value="anime">Anime</option>
          </select>
          {!fixedWatchedStatus && (
            <select value={watchedStatus} onChange={(e) => setWatchedStatus(e.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200">
              <option value="">All Status</option>
              <option value="watched">Watched</option>
              <option value="in_progress">In Progress</option>
              <option value="unwatched">Unwatched</option>
            </select>
          )}
          <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200">
            <option value="title">Sort: Title</option>
            <option value="release_date">Sort: Release Date</option>
            <option value="recently_added">Sort: Recently Added</option>
            <option value="last_watched">Sort: Last Watched</option>
            <option value="runtime">Sort: Runtime</option>
            <option value="community_rating">Sort: Community Rating</option>
            <option value="personal_rating">Sort: Personal Rating</option>
            <option value="completion">Sort: Completion %</option>
            <option value="play_count">Sort: Play Count</option>
          </select>
          <div className="flex rounded-lg border border-zinc-800 bg-zinc-900 p-0.5">
            <button onClick={() => setViewMode("grid")} className={`rounded p-1.5 ${viewMode === "grid" ? "bg-zinc-800 text-white" : "text-zinc-500"}`}><LayoutGrid className="h-3.5 w-3.5" /></button>
            <button onClick={() => setViewMode("list")} className={`rounded p-1.5 ${viewMode === "list" ? "bg-zinc-800 text-white" : "text-zinc-500"}`}><List className="h-3.5 w-3.5" /></button>
          </div>
        </div>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-6 gap-4">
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
                className="group cursor-pointer overflow-hidden rounded-xl border border-zinc-800/80 bg-zinc-900/60 transition hover:-translate-y-0.5 hover:border-zinc-600"
              >
                <ArtworkBackground
                  className="relative aspect-[2/3] bg-cover bg-center flex flex-col justify-between p-2.5"
                  src={it.cover_url} title={it.title}
                >
                  <div className="flex items-start justify-between">
                    <span className="rounded bg-black/70 px-1.5 py-0.5 text-[10px] font-medium text-zinc-200 backdrop-blur-sm">
                      {it.library_name || mediaTypeLabel(it.media_type)}
                    </span>
                    <div className="flex gap-1">
                      <button onClick={(e) => toggleWatchlist(e, it)} className="rounded-full bg-black/60 p-1" title="Toggle Watchlist">
                        <Bookmark className={`h-3 w-3 ${it.in_watchlist ? "fill-indigo-400 text-indigo-400" : "text-zinc-300"}`} />
                      </button>
                      <button onClick={(e) => toggleFav(e, it)} className="rounded-full bg-black/60 p-1" title="Favorite">
                        <Heart className={`h-3 w-3 ${it.is_favorite ? "fill-rose-500 text-rose-500" : "text-zinc-300"}`} />
                      </button>
                    </div>
                  </div>
                  <div>
                    <div className="flex items-center justify-between text-[10px] mb-1">
                      <span className="rounded bg-black/70 px-1.5 py-0.5 text-zinc-200">
                        {it.watch_progress.is_completed ? "Watched" : it.watch_progress.completion_percent > 0 ? `${Math.round(it.watch_progress.completion_percent)}%` : it.release_date?.slice(0, 4) || "—"}
                      </span>
                      {it.community_rating && (
                        <span className="flex items-center gap-0.5 rounded bg-black/70 px-1.5 py-0.5 text-amber-400">
                          <Star className="h-2.5 w-2.5 fill-amber-400" /> {it.community_rating.toFixed(1)}
                        </span>
                      )}
                    </div>
                    {it.watch_progress.completion_percent > 0 && (
                      <div className="h-1 w-full rounded-full bg-zinc-800 overflow-hidden">
                        <div className="h-full bg-indigo-500" style={{ width: `${Math.min(100, it.watch_progress.completion_percent)}%` }} />
                      </div>
                    )}
                  </div>
                </ArtworkBackground>
                <div className="p-2.5">
                  <div className="truncate text-sm font-medium text-zinc-100">{it.title}</div>
                  <div className="text-[11px] text-zinc-500">{mediaTypeLabel(it.media_type)} {it.release_date ? `· ${it.release_date.slice(0, 4)}` : ""}</div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="space-y-2">
            {data.items.map((it) => (
              <div key={it.id} onClick={() => navigate(`/item/${it.id}`)} className="flex cursor-pointer items-center justify-between rounded-lg border border-zinc-800 bg-zinc-900/50 px-4 py-3 hover:border-zinc-700">
                <div>
                  <div className="text-sm font-medium text-white">{it.title}</div>
                  <div className="text-xs text-zinc-500">{it.library_name || mediaTypeLabel(it.media_type)} · {it.release_date?.slice(0, 4) || "—"}</div>
                </div>
                <div className="text-xs text-zinc-400">
                  {it.watch_progress.is_completed ? "Watched" : `${Math.round(it.watch_progress.completion_percent)}%`}
                </div>
              </div>
            ))}
          </div>
        )
      ) : (
        <div className="rounded-2xl border border-dashed border-zinc-800 p-12 text-center text-sm text-zinc-500">
          No media items found. Connect &amp; sync Jellyfin in Integrations.
        </div>
      )}
    </div>
  );
};

export const WatchQueuePage: React.FC<{ mode: "continue" | "next_up" }> = ({ mode }) => {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const endpoint = mode === "continue" ? "/watch/continue-watching" : "/watch/next-up";
  const { data: items, isLoading } = useQuery({
    queryKey: ["watch-queue", mode],
    queryFn: () => apiFetch<any[]>(endpoint),
  });

  const handleRefresh = async () => {
    await apiFetch("/watch/refresh-queues", { method: "POST" });
    qc.invalidateQueries({ queryKey: ["watch-queue"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">{mode === "continue" ? "Continue Watching" : "Next Up"}</h1>
          <p className="text-xs text-zinc-400">
            {mode === "continue"
              ? "Partially watched movies and episodes from Jellyfin GetResumeItems."
              : "Recommended next episodes from Jellyfin GetNextUp."}
          </p>
        </div>
        <button onClick={handleRefresh} className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-500">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[1, 2, 3, 4].map((i) => <div key={i} className="h-36 animate-pulse rounded-2xl bg-zinc-900 border border-zinc-800" />)}
        </div>
      ) : items && items.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {items.map((q) => (
            <div key={q.id} className="flex gap-4 rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <ArtworkBackground
                onClick={() => q.library_item_id && navigate(`/item/${q.library_item_id}`)}
                className="h-32 w-24 shrink-0 cursor-pointer rounded-xl bg-cover bg-center border border-zinc-800"
                src={q.image_url} title={q.series_title || q.title}
              />
              <div className="flex-1 min-w-0 flex flex-col justify-between">
                <div>
                  {q.series_title && <div className="text-xs font-semibold text-indigo-400 truncate">{q.series_title}</div>}
                  <div className="text-sm font-semibold text-white truncate">
                    {q.season_number != null && q.episode_number != null ? `S${q.season_number}E${q.episode_number} · ` : ""}
                    {q.title}
                  </div>
                  {q.overview && <p className="mt-1 text-xs text-zinc-400 line-clamp-2">{q.overview}</p>}
                </div>
                <div className="space-y-2 pt-2">
                  {mode === "continue" && (
                    <div>
                      <div className="flex justify-between text-[11px] text-zinc-400 mb-1">
                        <span>{formatDurationFull(q.position_seconds)} / {formatDurationFull(q.runtime_seconds)}</span>
                        <span>{Math.round(q.completion_percent)}%</span>
                      </div>
                      <div className="h-1.5 w-full rounded-full bg-zinc-800 overflow-hidden">
                        <div className="h-full bg-indigo-500" style={{ width: `${Math.min(100, q.completion_percent)}%` }} />
                      </div>
                    </div>
                  )}
                  <div className="flex gap-2">
                    {q.library_item_id && (
                      <button onClick={() => navigate(`/item/${q.library_item_id}`)} className="rounded-lg border border-zinc-700 px-2.5 py-1 text-xs text-zinc-200 hover:bg-zinc-800">
                        Details
                      </button>
                    )}
                    {q.external_url && (
                      <a href={q.external_url} target="_blank" rel="noreferrer" className="flex items-center gap-1 rounded-lg bg-zinc-800 px-2.5 py-1 text-xs text-zinc-200 hover:bg-zinc-700">
                        <ExternalLink className="h-3 w-3" /> Open in Jellyfin
                      </a>
                    )}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed border-zinc-800 p-12 text-center text-sm text-zinc-500">
          {mode === "continue" ? "No resumable content in Jellyfin." : "No Next Up episodes recommended by Jellyfin."}
        </div>
      )}
    </div>
  );
};

export const NowWatchingPage: React.FC = () => {
  const { data, isLoading, refetch } = useQuery({
    queryKey: ["now-watching"],
    queryFn: () => apiFetch<{ checked_at: string; sessions: any[] }>("/watch/now-watching"),
    refetchInterval: 15000,
  });

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <Radio className="h-5 w-5 text-emerald-400" /> Now Watching
          </h1>
          <p className="text-xs text-zinc-400">Live active playback sessions from Jellyfin (refreshes every 15s).</p>
        </div>
        <button onClick={() => refetch()} className="flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 hover:bg-zinc-800">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {isLoading ? (
        <div className="h-32 animate-pulse rounded-2xl bg-zinc-900 border border-zinc-800" />
      ) : data && data.sessions.length > 0 ? (
        <div className="space-y-3">
          {data.sessions.map((s) => (
            <div key={s.session_id} className="flex gap-4 rounded-2xl border border-emerald-500/30 bg-emerald-500/5 p-5">
              <ArtworkBackground className="h-24 w-16 shrink-0 rounded-lg bg-cover bg-center border border-zinc-800" src={s.image_url} title={"Artwork"} />
              <div className="flex-1 space-y-2">
                <div className="flex items-center justify-between">
                  <div className="font-semibold text-white">
                    {s.series_name ? `${s.series_name} · ` : ""}
                    {s.season_number != null && s.episode_number != null ? `S${s.season_number}E${s.episode_number} ` : ""}
                    {s.title}
                  </div>
                  <span className="flex items-center gap-1 text-xs font-medium text-emerald-300">
                    {s.is_paused ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5 fill-emerald-300" />}
                    {s.is_paused ? "Paused" : "Playing"}
                  </span>
                </div>
                <div className="text-xs text-zinc-400">
                  {s.device_name || s.client} · {s.play_method || "Streaming"} · {s.server_name}
                </div>
                <div className="h-1.5 w-full rounded-full bg-zinc-800 overflow-hidden">
                  <div className="h-full bg-emerald-500" style={{ width: `${Math.min(100, s.completion_percent || 0)}%` }} />
                </div>
                <div className="text-[11px] text-zinc-400">
                  {formatDurationFull(s.position_seconds)} / {formatDurationFull(s.runtime_seconds)} ({Math.round(s.completion_percent || 0)}%)
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed border-zinc-800 p-12 text-center text-sm text-zinc-500">
          No active Jellyfin playback right now. Last checked: {data?.checked_at ? formatDate(data.checked_at) : "—"}
        </div>
      )}
    </div>
  );
};

export const RecentlyWatchedPage: React.FC = () => {
  const navigate = useNavigate();
  const [range, setRange] = useState("all");
  const { data: items } = useQuery({
    queryKey: ["recently-watched", range],
    queryFn: () => apiFetch<any[]>(`/watch/recently-watched?range=${range}`),
  });

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Recently Watched</h1>
          <p className="text-xs text-zinc-400">Items with recorded Jellyfin LastPlayedDate.</p>
        </div>
        <select value={range} onChange={(e) => setRange(e.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white">
          <option value="all">All Time</option>
          <option value="today">Today</option>
          <option value="7d">Last 7 Days</option>
          <option value="30d">Last 30 Days</option>
          <option value="year">This Year</option>
        </select>
      </div>
      <div className="space-y-2">
        {(items || []).map((it) => (
          <div key={it.id} onClick={() => navigate(`/item/${it.id}`)} className="flex cursor-pointer items-center justify-between rounded-xl border border-zinc-800 bg-[#111115] px-4 py-3 hover:border-zinc-700">
            <div>
              <div className="text-sm font-medium text-white">{it.title}</div>
              <div className="text-xs text-zinc-500">{it.library_name || mediaTypeLabel(it.media_type)} · Plays: {it.watch_progress.play_count}</div>
            </div>
            <div className="text-xs text-zinc-400">{formatDate(it.watch_progress.last_played_at)}</div>
          </div>
        ))}
        {(!items || items.length === 0) && <div className="rounded-2xl border border-dashed border-zinc-800 p-12 text-center text-sm text-zinc-500">No recently watched items recorded.</div>}
      </div>
    </div>
  );
};

export const RecentlyAddedPage: React.FC = () => {
  const navigate = useNavigate();
  const { data: items } = useQuery({
    queryKey: ["recently-added"],
    queryFn: () => apiFetch<any[]>("/watch/recently-added"),
  });

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white">Recently Added</h1>
        <p className="text-xs text-zinc-400">Ordered by Jellyfin creation date.</p>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 lg:grid-cols-6 gap-4">
        {(items || []).map((it) => (
          <div key={it.id} onClick={() => navigate(`/item/${it.id}`)} className="cursor-pointer overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900/60 hover:border-zinc-600">
            <ArtworkBackground className="aspect-[2/3] bg-cover bg-center" src={it.cover_url} title={it.title} />
            <div className="p-2.5">
              <div className="truncate text-sm font-medium text-white">{it.title}</div>
              <div className="text-[11px] text-zinc-500">{formatDate(it.date_created_provider)}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export const DynamicJellyfinLibraryPage: React.FC = () => {
  const { libId } = useParams<{ libId: string }>();
  const navigate = useNavigate();
  const { data, isLoading } = useQuery({
    queryKey: ["jf-library-view", libId],
    queryFn: () => apiFetch<{ library: any; items: any[] }>(`/watch/library/${libId}`),
    enabled: Boolean(libId),
  });

  if (isLoading || !data) {
    return <div className="h-64 animate-pulse rounded-2xl bg-zinc-900 border border-zinc-800 max-w-7xl mx-auto" />;
  }

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">{data.library.display_name}</h1>
          <p className="text-xs text-zinc-400">
            {data.library.total_count} items · {data.library.watched_count} watched · {data.library.unwatched_count} unwatched · {data.library.continue_watching_count} in progress
          </p>
        </div>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4">
        {data.items.map((it) => (
          <div key={it.id} onClick={() => navigate(`/item/${it.id}`)} className="cursor-pointer overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900/60 hover:border-zinc-600">
            <ArtworkBackground className="aspect-[2/3] bg-cover bg-center flex items-end p-2" src={it.cover_url} title={it.title}>
              {it.watch_progress.completion_percent > 0 && (
                <div className="h-1 w-full rounded-full bg-zinc-800 overflow-hidden">
                  <div className="h-full bg-indigo-500" style={{ width: `${Math.min(100, it.watch_progress.completion_percent)}%` }} />
                </div>
              )}
            </ArtworkBackground>
            <div className="p-2.5">
              <div className="truncate text-sm font-medium text-white">{it.title}</div>
              <div className="text-[11px] text-zinc-500">{it.watch_progress.is_completed ? "Watched" : it.release_date?.slice(0, 4) || mediaTypeLabel(it.media_type)}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
