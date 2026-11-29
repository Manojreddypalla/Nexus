import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Star, Clock, BookOpen, Film, Gamepad2, CheckCircle2, Archive, Heart, RotateCcw } from "lucide-react";
import { formatHours, getCoverGradient, mediaTypeLabel, statusLabel } from "../lib/format";
import { resolveMediaUrl } from "../lib/serverConfig";

export interface LibraryItemSummary {
  id: string;
  media_type: string;
  title: string;
  release_date?: string | null;
  genres: string[];
  source: string;
  sources?: string[];
  status: string;
  is_favorite: boolean;
  is_archived?: boolean;
  is_available_on_provider?: boolean;
  cover_url?: string | null;
  banner_url?: string | null;
  rating?: number | null;
  game?: {
    effective_playtime_seconds: number;
    playtime_available?: boolean;
    steam_playtime_seconds: number;
    is_installed: boolean;
  };
  movie?: { completion_percent: number; is_completed: boolean; runtime_seconds?: number | null };
  tv?: { completion_percent: number; is_completed: boolean; total_episodes: number };
  reading?: { total_books: number; books_completed: number; reading_status: string };
}

interface MediaCardProps {
  item: LibraryItemSummary;
  viewMode: "grid" | "list" | "compact";
  cardSize?: "small" | "medium" | "large";
  onQuickAction?: (item: LibraryItemSummary, action: "favorite" | "complete" | "archive" | "restore") => void;
}

export const MediaCard: React.FC<MediaCardProps> = ({
  item,
  viewMode,
  cardSize = "medium",
  onQuickAction,
}) => {
  const navigate = useNavigate();
  const [menuPos, setMenuPos] = useState<{ x: number; y: number } | null>(null);
  const [failedCoverUrl, setFailedCoverUrl] = useState<string | null>(null);
  const resolvedCover = item.cover_url ? resolveMediaUrl(item.cover_url) : undefined;
  const showCover = Boolean(resolvedCover && failedCoverUrl !== resolvedCover);

  const handleContextMenu = (e: React.MouseEvent) => {
    e.preventDefault();
    setMenuPos({ x: e.clientX, y: e.clientY });
  };

  const subtitle = (() => {
    if (item.game) return item.game.playtime_available === false ? "Playtime unavailable" : formatHours(item.game.effective_playtime_seconds);
    if (item.reading) return `${item.reading.books_completed}/${item.reading.total_books} vols`;
    if (item.movie) return item.movie.is_completed ? "Watched" : `${Math.round(item.movie.completion_percent)}%`;
    if (item.tv) return `${Math.round(item.tv.completion_percent)}%`;
    return mediaTypeLabel(item.media_type);
  })();

  const TypeIcon = item.media_type === "game" ? Gamepad2 : item.media_type === "manga" || item.media_type === "comic" ? BookOpen : Film;

  const contextMenu = menuPos && (
    <>
      <div className="fixed inset-0 z-40" onClick={() => setMenuPos(null)} />
      <div
        className="fixed z-50 w-48 rounded-lg border border-zinc-800 bg-zinc-950/95 p-1.5 shadow-2xl backdrop-blur-md text-xs"
        style={{
          top: typeof window !== "undefined" ? Math.min(menuPos.y, Math.max(8, window.innerHeight - 220)) : menuPos.y,
          left: typeof window !== "undefined" ? Math.min(menuPos.x, Math.max(8, window.innerWidth - 200)) : menuPos.x,
        }}
      >
        <button
          onClick={() => { setMenuPos(null); navigate(`/item/${item.id}`); }}
          className="flex w-full items-center gap-2 rounded px-2.5 py-1.5 text-left text-zinc-200 hover:bg-zinc-800"
        >
          Open Details
        </button>
        {onQuickAction && (
          <>
            <button
              onClick={() => { setMenuPos(null); onQuickAction(item, "favorite"); }}
              className="flex w-full items-center gap-2 rounded px-2.5 py-1.5 text-left text-zinc-200 hover:bg-zinc-800"
            >
              <Heart className="h-3.5 w-3.5 text-rose-400" />
              {item.is_favorite ? "Unfavorite" : "Favorite"}
            </button>
            <button
              onClick={() => { setMenuPos(null); onQuickAction(item, "complete"); }}
              className="flex w-full items-center gap-2 rounded px-2.5 py-1.5 text-left text-zinc-200 hover:bg-zinc-800"
            >
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
              Mark Completed
            </button>
            {item.is_archived ? (
              <button
                onClick={() => { setMenuPos(null); onQuickAction(item, "restore"); }}
                className="flex w-full items-center gap-2 rounded px-2.5 py-1.5 text-left text-emerald-300 hover:bg-zinc-800"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Restore from Archive
              </button>
            ) : (
              <button
                onClick={() => { setMenuPos(null); onQuickAction(item, "archive"); }}
                className="flex w-full items-center gap-2 rounded px-2.5 py-1.5 text-left text-zinc-400 hover:bg-zinc-800"
              >
                <Archive className="h-3.5 w-3.5" />
                Archive
              </button>
            )}
          </>
        )}
      </div>
    </>
  );

  if (viewMode === "list" || viewMode === "compact") {
    return (
      <>
        <div
          data-library-item={item.id}
          onClick={() => navigate(`/item/${item.id}`)}
          onContextMenu={handleContextMenu}
          className={`group flex cursor-pointer items-center justify-between rounded-lg border border-zinc-800/70 bg-zinc-900/50 px-4 transition hover:border-zinc-700 hover:bg-zinc-900 ${
            viewMode === "compact" ? "py-2" : "py-3"
          }`}
        >
          <div className="flex items-center gap-3 min-w-0">
            <div
              className="relative h-9 w-7 shrink-0 overflow-hidden rounded border border-zinc-800 flex items-center justify-center"
              style={{
                backgroundImage: getCoverGradient(item.title),
              }}
            >
              {showCover ? (
                <img
                  src={resolvedCover}
                  alt={item.title}
                  loading="lazy"
                  decoding="async"
                  onError={() => setFailedCoverUrl(resolvedCover ?? null)}
                  className="absolute inset-0 h-full w-full object-cover"
                />
              ) : (
                <TypeIcon className="h-3.5 w-3.5 text-white/50" />
              )}
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="truncate font-medium text-sm text-zinc-100 group-hover:text-white">{item.title}</span>
                {(item.sources || [item.source]).includes("epic") && <span className="rounded bg-zinc-700 px-1.5 py-0.5 text-[9px] text-white">EPIC</span>}
                {item.is_available_on_provider === false && (
                  <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-300">Unavailable</span>
                )}
              </div>
              {viewMode === "list" && (
                <div className="text-xs text-zinc-500 truncate">
                  {mediaTypeLabel(item.media_type)} · {item.source} · {item.genres.slice(0, 2).join(", ")}
                </div>
              )}
            </div>
          </div>
          <div className="flex items-center gap-3 shrink-0 text-xs text-zinc-400">
            <span>{subtitle}</span>
            {item.rating !== null && item.rating !== undefined && (
              <span className="flex items-center gap-1 text-amber-400 font-medium">
                <Star className="h-3 w-3 fill-amber-400" />
                {item.rating.toFixed(1)}
              </span>
            )}
            {onQuickAction && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onQuickAction(item, "favorite");
                }}
                className="flex h-8 w-8 items-center justify-center rounded-lg hover:bg-zinc-800 touch-manipulation"
                title={item.is_favorite ? "Unfavorite" : "Favorite"}
                aria-label={item.is_favorite ? "Unfavorite" : "Favorite"}
              >
                <Heart className={`h-3.5 w-3.5 ${item.is_favorite ? "fill-rose-500 text-rose-500" : "text-zinc-500"}`} />
              </button>
            )}
          </div>
        </div>
        {contextMenu}
      </>
    );
  }

  const isSmall = cardSize === "small";
  const isLarge = cardSize === "large";

  return (
    <>
      <div
        data-library-item={item.id}
        onClick={() => navigate(`/item/${item.id}`)}
        onContextMenu={handleContextMenu}
        className="group relative min-w-0 cursor-pointer overflow-hidden rounded-xl border border-zinc-800/80 bg-zinc-900/60 transition duration-200 hover:-translate-y-0.5 hover:border-zinc-600/80 hover:shadow-xl hover:shadow-black/50"
      >
        <div
          className={`relative w-full aspect-[2/3] overflow-hidden flex flex-col justify-between ${
            isSmall ? "p-1.5 sm:p-2" : isLarge ? "p-3 sm:p-3.5" : "p-2.5 sm:p-3"
          }`}
          style={{
            backgroundImage: getCoverGradient(item.title),
          }}
        >
          {showCover && (
            <img
              src={resolvedCover}
              alt={item.title}
              loading="lazy"
              decoding="async"
              onError={() => setFailedCoverUrl(resolvedCover ?? null)}
              className="absolute inset-0 h-full w-full object-cover"
            />
          )}
          <div className="relative z-10 flex items-start justify-between gap-1">
            <span
              className={
                isSmall
                  ? "hidden sm:inline-block max-w-[calc(100%-2.25rem)] truncate rounded bg-black/60 px-1.5 py-0.5 text-[9px] font-medium uppercase tracking-wider text-zinc-200 backdrop-blur-sm"
                  : isLarge
                  ? "rounded-md bg-black/60 px-2.5 py-1 text-[11px] font-medium uppercase tracking-wider text-zinc-200 backdrop-blur-sm"
                  : "max-w-[calc(100%-2.5rem)] truncate rounded-md bg-black/60 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-zinc-200 backdrop-blur-sm"
              }
            >
              {mediaTypeLabel(item.media_type)}
            </span>
            <button
              onClick={(e) => {
                e.stopPropagation();
                onQuickAction?.(item, "favorite");
              }}
              className={`ml-auto flex shrink-0 items-center justify-center rounded-full bg-black/60 backdrop-blur-sm transition hover:bg-black/80 touch-manipulation ${
                isSmall ? "h-7 w-7" : isLarge ? "h-9 w-9" : "h-8 w-8"
              }`}
              title={item.is_favorite ? "Unfavorite" : "Favorite"}
              aria-label={item.is_favorite ? "Unfavorite" : "Favorite"}
            >
              <Heart className={`${isLarge ? "h-4 w-4" : "h-3.5 w-3.5"} ${item.is_favorite ? "fill-rose-500 text-rose-500" : "text-zinc-300"}`} />
            </button>
          </div>

          {!showCover && (
            <div className={`relative z-10 my-auto text-center ${isSmall ? "px-1" : "px-2"}`}>
              <TypeIcon className={`mx-auto text-white/30 ${isSmall ? "mb-1 h-5 w-5" : isLarge ? "mb-2 h-8 w-8" : "mb-2 h-7 w-7"}`} />
              <div
                className={`font-semibold text-white/90 ${
                  isSmall ? "text-xs leading-tight line-clamp-2" : isLarge ? "text-base leading-snug line-clamp-3" : "text-sm leading-snug line-clamp-3"
                }`}
              >
                {item.title}
              </div>
            </div>
          )}

          <div className={`relative z-10 flex items-center justify-between gap-1 min-w-0 ${isSmall ? "text-[10px]" : isLarge ? "text-xs" : "text-[11px]"}`}>
            <span className="flex min-w-0 items-center gap-1 rounded bg-black/70 px-1.5 py-0.5 text-zinc-200 backdrop-blur-sm">
              <Clock className="h-3 w-3 shrink-0 text-zinc-400" />
              <span className="truncate">{subtitle}</span>
            </span>
            {item.rating !== null && item.rating !== undefined && (
              <span className="flex shrink-0 items-center gap-0.5 sm:gap-1 rounded bg-black/70 px-1.5 py-0.5 font-semibold text-amber-400 backdrop-blur-sm">
                <Star className="h-3 w-3 fill-amber-400" />
                {item.rating.toFixed(1)}
              </span>
            )}
          </div>
        </div>

        <div className={isSmall ? "p-2" : isLarge ? "p-3.5" : "p-2.5"}>
          <div
            className={`font-medium text-zinc-100 group-hover:text-white ${
              isSmall ? "text-xs leading-tight line-clamp-2" : isLarge ? "text-base font-semibold leading-snug line-clamp-2" : "text-sm leading-snug line-clamp-2"
            }`}
          >
            {item.title}
          </div>
          <div className={`mt-1 flex items-center justify-between gap-1.5 text-zinc-500 ${isSmall ? "text-[10px]" : isLarge ? "text-xs text-zinc-400" : "text-[11px]"}`}>
            <span className="truncate capitalize">{statusLabel(item.status, item.media_type, item.game?.effective_playtime_seconds)}</span>
            <span className={`shrink-0 uppercase text-zinc-600 ${isSmall ? "hidden sm:inline text-[9px]" : "text-[10px]"}`}>
              {(item.sources || [item.source]).join(" · ")}
            </span>
          </div>
        </div>
      </div>
      {contextMenu}
    </>
  );
};
