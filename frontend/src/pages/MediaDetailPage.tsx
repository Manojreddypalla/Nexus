import React, { useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Play,
  Square,
  Edit3,
  Heart,
  Star,
  Upload,
  Plus,
  ExternalLink,
  Maximize2,
  X,
  ArrowLeft,
  AlertTriangle,
  RotateCcw,
  Trophy,
  Trash2,
  Link as LinkIcon,
  Bookmark,
} from "lucide-react";
import { apiFetch } from "../lib/api";
import { formatHours, formatDurationFull, formatDate, getCoverGradient, mediaTypeLabel, statusLabel } from "../lib/format";
import { resolveMediaUrl } from "../lib/serverConfig";
import { useFavorite } from "../lib/useFavorite";
import { invalidateLibraryViews } from "../lib/libraryQueries";

export const MediaDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const favorite = useFavorite();

  const [editing, setEditing] = useState(false);
  const [editTitle, setEditTitle] = useState("");
  const [editOriginalTitle, setEditOriginalTitle] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editStatus, setEditStatus] = useState("");
  const [editReleaseDate, setEditReleaseDate] = useState("");
  const [editDeveloper, setEditDeveloper] = useState("");
  const [editPublisher, setEditPublisher] = useState("");
  const [editAuthor, setEditAuthor] = useState("");
  const [editArtist, setEditArtist] = useState("");
  const [editGenres, setEditGenres] = useState("");
  const [editTags, setEditTags] = useState("");

  const [fullscreenArt, setFullscreenArt] = useState<string | null>(null);
  const [artUrlInput, setArtUrlInput] = useState("");
  const [artKind, setArtKind] = useState<"cover" | "banner" | "icon">("cover");
  const [adjHours, setAdjHours] = useState("");
  const [adjReason, setAdjReason] = useState("External / pre-Steam playtime");
  const [overrideHours, setOverrideHours] = useState("");
  const [manualSessionDate, setManualSessionDate] = useState(() => new Date().toISOString().slice(0, 16));
  const [manualSessionMinutes, setManualSessionMinutes] = useState("");
  const [manualSessionNotes, setManualSessionNotes] = useState("");
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [editingSessionMinutes, setEditingSessionMinutes] = useState("");
  const [editingSessionNotes, setEditingSessionNotes] = useState("");
  const [ratingInput, setRatingInput] = useState("");
  const [reviewBody, setReviewBody] = useState("");

  const { data: item, isLoading } = useQuery({
    queryKey: ["item", id],
    queryFn: () => apiFetch<any>(`/library/${id}`),
    enabled: Boolean(id),
  });

  if (isLoading || !item) {
    return <div className="h-96 animate-pulse rounded-2xl bg-zinc-900 border border-zinc-800 max-w-6xl mx-auto" />;
  }

  const gd = item.game_details;
  const activeSession = gd?.sessions?.find((s: any) => s.is_active);

  const startEdit = () => {
    setEditTitle(item.title || "");
    setEditOriginalTitle(item.original_title || "");
    setEditDesc(item.description || "");
    setEditStatus(item.status || "");
    setEditReleaseDate(item.release_date || "");
    setEditDeveloper(item.developer || "");
    setEditPublisher(item.publisher || "");
    setEditAuthor(item.author || "");
    setEditArtist(item.artist || "");
    setEditGenres((item.genres || []).join(", "));
    setEditTags((item.tags || []).join(", "));
    setEditing(true);
  };

  const saveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    const edited: Record<string, unknown> = {
        title: editTitle,
        original_title: editOriginalTitle || null,
        description: editDesc || null,
        status: editStatus,
        release_date: editReleaseDate || null,
        developer: editDeveloper || null,
        publisher: editPublisher || null,
        author: editAuthor || null,
        artist: editArtist || null,
        genres: editGenres.split(",").map((s) => s.trim()).filter(Boolean),
        tags: editTags.split(",").map((s) => s.trim()).filter(Boolean),
      };
    const changes = Object.fromEntries(Object.entries(edited).filter(([key, value]) =>
      JSON.stringify(value) !== JSON.stringify(item[key] ?? null)
    ));
    await apiFetch(`/library/${item.id}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    });
    setEditing(false);
    void invalidateLibraryViews(qc);
    qc.invalidateQueries({ queryKey: ["library"] });
  };

  const toggleFavorite = async () => {
    favorite.toggleFavorite(item);
  };

  const handleArtworkUpload = async (file: File, kind: string = "cover") => {
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("file", file);
    await apiFetch(`/artwork/upload/${item.id}`, { method: "POST", body: fd });
    void invalidateLibraryViews(qc);
    qc.invalidateQueries({ queryKey: ["library"] });
  };

  const handleArtworkUrl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!artUrlInput.trim()) return;
    await apiFetch(`/artwork/url/${item.id}`, {
      method: "POST",
      body: JSON.stringify({ kind: artKind, url: artUrlInput.trim() }),
    });
    setArtUrlInput("");
    void invalidateLibraryViews(qc);
    qc.invalidateQueries({ queryKey: ["library"] });
  };

  const handleResetArtwork = async (kind: string) => {
    await apiFetch(`/artwork/reset/${item.id}?kind=${kind}`, { method: "POST" });
    void invalidateLibraryViews(qc);
    qc.invalidateQueries({ queryKey: ["library"] });
  };

  const handleDeleteItem = async () => {
    if (!window.confirm(`Delete "${item.title}" from Nexus? (This never deletes files on Jellyfin/Komga/disk)`)) return;
    await apiFetch(`/library/${item.id}?suppress=true`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["library"] });
    navigate(-1);
  };

  const handleStartTimer = async () => {
    await apiFetch(`/games/${item.id}/sessions/start`, { method: "POST", body: JSON.stringify({}) });
    void invalidateLibraryViews(qc);
  };

  const handleStopTimer = async (sessionId: string) => {
    await apiFetch(`/games/${item.id}/sessions/${sessionId}/stop`, { method: "POST" });
    void invalidateLibraryViews(qc);
  };

  const handleAddAdjustment = async (e: React.FormEvent) => {
    e.preventDefault();
    const hours = parseFloat(adjHours);
    if (isNaN(hours) || hours === 0) return;
    await apiFetch(`/games/${item.id}/adjustments`, {
      method: "POST",
      body: JSON.stringify({ delta_seconds: Math.round(hours * 3600), reason: adjReason }),
    });
    setAdjHours("");
    void invalidateLibraryViews(qc);
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const handleSetPlaytimeOverride = async (e: React.FormEvent) => {
    e.preventDefault();
    const hours = parseFloat(overrideHours);
    if (isNaN(hours) || hours < 0) return;
    await apiFetch(`/games/${item.id}/playtime-override`, {
      method: "PUT",
      body: JSON.stringify({ override_seconds: Math.round(hours * 3600) }),
    });
    setOverrideHours("");
    void invalidateLibraryViews(qc);
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const handleClearPlaytimeOverride = async () => {
    await apiFetch(`/games/${item.id}/playtime-override`, {
      method: "PUT",
      body: JSON.stringify({ override_seconds: null }),
    });
    void invalidateLibraryViews(qc);
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const handleAddManualSession = async (e: React.FormEvent) => {
    e.preventDefault();
    const mins = parseFloat(manualSessionMinutes);
    if (isNaN(mins) || mins <= 0) return;
    await apiFetch(`/games/${item.id}/sessions`, {
      method: "POST",
      body: JSON.stringify({
        started_at: new Date(manualSessionDate).toISOString(),
        duration_seconds: Math.round(mins * 60),
        source: "manual",
        notes: manualSessionNotes || null,
      }),
    });
    setManualSessionMinutes("");
    setManualSessionNotes("");
    void invalidateLibraryViews(qc);
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["analytics-overview"] });
  };

  const handleSaveSessionEdit = async (sessionId: string) => {
    const mins = parseFloat(editingSessionMinutes);
    if (isNaN(mins) || mins < 0) return;
    await apiFetch(`/games/${item.id}/sessions/${sessionId}`, {
      method: "PATCH",
      body: JSON.stringify({
        duration_seconds: Math.round(mins * 60),
        notes: editingSessionNotes,
      }),
    });
    setEditingSessionId(null);
    void invalidateLibraryViews(qc);
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["analytics-overview"] });
  };

  const handleDeleteSession = async (sessionId: string) => {
    await apiFetch(`/games/${item.id}/sessions/${sessionId}`, { method: "DELETE" });
    void invalidateLibraryViews(qc);
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["analytics-overview"] });
  };

  const handleSaveRating = async () => {
    const score = parseFloat(ratingInput);
    if (isNaN(score) || score < 0 || score > 10) return;
    await apiFetch(`/library/${item.id}/rating`, { method: "PUT", body: JSON.stringify({ score }) });
    void invalidateLibraryViews(qc);
  };

  const handleSaveReview = async () => {
    await apiFetch(`/library/${item.id}/review`, { method: "PUT", body: JSON.stringify({ body: reviewBody }) });
    void invalidateLibraryViews(qc);
  };

  const toggleBookCompleted = async (bookId: string, current: boolean) => {
    await apiFetch(`/read/${item.id}/progress`, {
      method: "PUT",
      body: JSON.stringify({ book_id: bookId, completed: !current }),
    });
    void invalidateLibraryViews(qc);
  };

  const handleRestoreField = async (fieldName: string) => {
    await apiFetch(`/library/${item.id}/restore-field?field_name=${encodeURIComponent(fieldName)}`, {
      method: "POST",
    });
    void invalidateLibraryViews(qc);
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <button onClick={() => navigate(-1)} className="flex items-center gap-1.5 text-xs text-zinc-400 hover:text-white">
          <ArrowLeft className="h-3.5 w-3.5" /> Back
        </button>
        <button onClick={handleDeleteItem} className="flex items-center gap-1 text-xs text-zinc-500 hover:text-rose-400">
          <Trash2 className="h-3.5 w-3.5" /> Delete Item
        </button>
      </div>

      {/* Hero Banner */}
      <div
        className="relative overflow-hidden rounded-2xl border border-zinc-800 bg-zinc-900 p-6 md:p-8"
        style={{
          backgroundImage: item.banner_url
            ? `linear-gradient(to top, #09090b 10%, rgba(9,9,11,0.7) 60%, rgba(9,9,11,0.4) 100%), url(${item.banner_url})`
            : getCoverGradient(item.title),
          backgroundSize: "cover",
          backgroundPosition: "center",
        }}
      >
        <div className="relative z-10 flex flex-col gap-6 md:flex-row md:items-end">
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const f = e.dataTransfer.files[0];
              if (f) handleArtworkUpload(f, "cover");
            }}
            onClick={() => item.cover_url && setFullscreenArt(item.cover_url)}
            className="group relative h-56 w-40 shrink-0 cursor-pointer overflow-hidden rounded-xl border border-zinc-700/80 bg-zinc-950 shadow-2xl"
            style={{
              backgroundImage: item.cover_url ? `url(${item.cover_url})` : getCoverGradient(item.title),
              backgroundSize: "cover",
              backgroundPosition: "center",
            }}
            title="Drag & drop image to replace cover, or click to preview"
          >
            {item.cover_url && (
              <div className="absolute top-2 right-2 rounded bg-black/60 p-1 opacity-0 group-hover:opacity-100 transition">
                <Maximize2 className="h-3.5 w-3.5 text-white" />
              </div>
            )}
          </div>

          <div className="flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-md bg-indigo-500/20 border border-indigo-500/30 px-2 py-0.5 font-medium text-indigo-300">
                {mediaTypeLabel(item.media_type)}
              </span>
              <span className="rounded-md bg-zinc-800/90 px-2 py-0.5 text-zinc-300 uppercase">{item.source}</span>
              <span className="rounded-md bg-zinc-800/90 px-2 py-0.5 text-zinc-300 capitalize">{statusLabel(item.status, item.media_type, gd?.effective_playtime_seconds)}</span>
              {item.is_available_on_provider === false && (
                <span className="rounded-md bg-amber-500/20 px-2 py-0.5 text-amber-300">Removed from Provider</span>
              )}
            </div>

            <h1 className="text-3xl font-bold tracking-tight text-white">{item.title}</h1>
            <p className="max-w-2xl text-sm text-zinc-300 leading-relaxed">{item.description || "No description provided."}</p>

            <div className="flex flex-wrap items-center gap-3 pt-2">
              {item.media_type === "game" && (
                activeSession ? (
                  <button
                    onClick={() => handleStopTimer(activeSession.id)}
                    className="flex items-center gap-2 rounded-lg bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-500"
                  >
                    <Square className="h-3.5 w-3.5 fill-white" /> Stop Session Timer
                  </button>
                ) : (
                  <button
                    onClick={handleStartTimer}
                    className="flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    <Play className="h-3.5 w-3.5 fill-white" /> Start Session
                  </button>
                )
              )}

              <button
                onClick={startEdit}
                className="flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900/90 px-3.5 py-2 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
              >
                <Edit3 className="h-3.5 w-3.5" /> Edit Metadata
              </button>

              <button
                onClick={toggleFavorite}
                className={`flex items-center gap-1.5 rounded-lg border px-3.5 py-2 text-xs font-medium ${
                  item.is_favorite ? "border-rose-500/40 bg-rose-500/15 text-rose-300" : "border-zinc-700 bg-zinc-900/90 text-zinc-300"
                }`}
              >
                <Heart className={`h-3.5 w-3.5 ${item.is_favorite ? "fill-rose-400" : ""}`} /> Favorite
              </button>
              {favorite.error && <p role="alert" className="text-xs text-rose-300">Could not save favorite: {favorite.error.message}</p>}

              {["movie", "tv_show", "anime"].includes(item.media_type) && (
                <button
                  onClick={async () => {
                    await apiFetch(`/watch/${item.id}/watchlist`, { method: "PUT" });
                    void invalidateLibraryViews(qc);
                  }}
                  className={`flex items-center gap-1.5 rounded-lg border px-3.5 py-2 text-xs font-medium ${
                    item.in_watchlist ? "border-indigo-500/40 bg-indigo-500/15 text-indigo-300" : "border-zinc-700 bg-zinc-900/90 text-zinc-300"
                  }`}
                >
                  <Bookmark className={`h-3.5 w-3.5 ${item.in_watchlist ? "fill-indigo-400" : ""}`} /> Watchlist
                </button>
              )}

              <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900/90 px-3.5 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-800">
                <Upload className="h-3.5 w-3.5" /> Upload Cover
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleArtworkUpload(f, "cover");
                  }}
                />
              </label>

              {item.external_identifiers?.[0]?.external_url && (
                <a
                  href={item.external_identifiers[0].external_url}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900/90 px-3.5 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-800"
                >
                  <ExternalLink className="h-3.5 w-3.5" /> Open in {item.source}
                </a>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Overridden Fields Banner */}
      {item.overrides && item.overrides.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-zinc-800 bg-zinc-900/60 px-4 py-2.5 text-xs">
          <span className="text-zinc-400">
            Local overrides protected from provider sync: <strong className="text-zinc-200">{item.overrides.join(", ")}</strong>
          </span>
          <div className="flex flex-wrap gap-1.5">
            {item.overrides.map((f: string) => (
              <button
                key={f}
                onClick={() => handleRestoreField(f)}
                className="flex items-center gap-1 rounded border border-zinc-700 px-2 py-0.5 text-[11px] text-zinc-300 hover:bg-zinc-800"
              >
                <RotateCcw className="h-3 w-3" /> Reset {f}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Artwork URL & Reset Bar */}
      <form onSubmit={handleArtworkUrl} className="rounded-2xl border border-zinc-800 bg-[#111115] p-4 flex flex-wrap items-center gap-2 text-xs">
        <LinkIcon className="h-4 w-4 text-zinc-500" />
        <select value={artKind} onChange={(e) => setArtKind(e.target.value as any)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-white">
          <option value="cover">Cover</option>
          <option value="banner">Banner</option>
          <option value="icon">Icon</option>
        </select>
        <input value={artUrlInput} onChange={(e) => setArtUrlInput(e.target.value)} placeholder="Paste image URL (https://...)" className="flex-1 min-w-[200px] rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-white" />
        <button type="submit" className="rounded-lg bg-zinc-800 px-3 py-1.5 text-white hover:bg-zinc-700">Apply URL</button>
        <button type="button" onClick={() => handleResetArtwork(artKind)} className="rounded-lg border border-zinc-800 px-3 py-1.5 text-zinc-400 hover:text-white">
          Reset {artKind} to Provider
        </button>
      </form>

      {/* Playtime Engine (Games) */}
      {gd && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2 rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Playtime Accounting</h2>
              <span className="text-2xl font-bold text-indigo-400">{formatHours(gd.effective_playtime_seconds)}</span>
            </div>

            {gd.overlap_flagged && (
              <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
                <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
                <span>{gd.overlap_note}</span>
              </div>
            )}

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="rounded-xl bg-zinc-900/80 p-3 border border-zinc-800/60">
                <div className="text-zinc-500">Steam Imported</div>
                <div className="mt-1 text-base font-semibold text-white">{formatHours(gd.steam_playtime_seconds)}</div>
              </div>
              <div className="rounded-xl bg-zinc-900/80 p-3 border border-zinc-800/60">
                <div className="text-zinc-500">Manual Sessions</div>
                <div className="mt-1 text-base font-semibold text-white">{formatHours(gd.manual_sessions_seconds)}</div>
              </div>
              <div className="rounded-xl bg-zinc-900/80 p-3 border border-zinc-800/60">
                <div className="text-zinc-500">Adjustments</div>
                <div className="mt-1 text-base font-semibold text-white">{formatHours(gd.adjustment_seconds)}</div>
              </div>
              <div className="rounded-xl bg-zinc-900/80 p-3 border border-zinc-800/60">
                <div className="text-zinc-500">Last Played</div>
                <div className="mt-1 text-sm font-semibold text-white">{formatDate(gd.last_played_at)}</div>
              </div>
            </div>

            <form onSubmit={handleAddAdjustment} className="flex flex-wrap items-end gap-2 pt-2 border-t border-zinc-800">
              <div>
                <label className="mb-1 block text-[11px] text-zinc-400">Adjust Hours (+/-)</label>
                <input
                  type="number"
                  step="0.5"
                  value={adjHours}
                  onChange={(e) => setAdjHours(e.target.value)}
                  placeholder="e.g. 50"
                  className="w-28 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white"
                />
              </div>
              <div className="flex-1 min-w-[180px]">
                <label className="mb-1 block text-[11px] text-zinc-400">Reason</label>
                <input
                  value={adjReason}
                  onChange={(e) => setAdjReason(e.target.value)}
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white"
                />
              </div>
              <button type="submit" className="flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500">
                <Plus className="h-3.5 w-3.5" /> Apply
              </button>
            </form>

            <form onSubmit={handleSetPlaytimeOverride} className="flex flex-wrap items-end gap-2 pt-2 border-t border-zinc-800/70">
              <div>
                <label className="mb-1 block text-[11px] text-zinc-400">Playtime Override (Hours)</label>
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  value={overrideHours}
                  onChange={(e) => setOverrideHours(e.target.value)}
                  placeholder={gd.display_override_seconds != null ? String((gd.display_override_seconds / 3600).toFixed(1)) : "Optional"}
                  className="w-32 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white"
                />
              </div>
              <button type="submit" className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800">
                Set Override
              </button>
              {gd.display_override_seconds != null && (
                <button
                  type="button"
                  onClick={handleClearPlaytimeOverride}
                  className="flex items-center gap-1 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-300 hover:bg-amber-500/20"
                >
                  <RotateCcw className="h-3 w-3" /> Reset Override ({formatDurationFull(gd.display_override_seconds)})
                </button>
              )}
            </form>
          </div>

          <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
            <h2 className="text-sm font-semibold text-white">Recent Sessions</h2>
            <form onSubmit={handleAddManualSession} className="space-y-2 rounded-xl border border-zinc-800/80 bg-zinc-900/50 p-3">
              <div className="text-[11px] font-medium text-zinc-400">Log Dated Session</div>
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="datetime-local"
                  value={manualSessionDate}
                  onChange={(e) => setManualSessionDate(e.target.value)}
                  className="rounded-lg border border-zinc-800 bg-zinc-950 px-2 py-1 text-[11px] text-white"
                  required
                />
                <input
                  type="number"
                  min="1"
                  step="1"
                  value={manualSessionMinutes}
                  onChange={(e) => setManualSessionMinutes(e.target.value)}
                  placeholder="Minutes (e.g. 45)"
                  className="rounded-lg border border-zinc-800 bg-zinc-950 px-2 py-1 text-[11px] text-white"
                  required
                />
              </div>
              <div className="flex gap-2">
                <input
                  value={manualSessionNotes}
                  onChange={(e) => setManualSessionNotes(e.target.value)}
                  placeholder="Notes (optional)"
                  className="flex-1 rounded-lg border border-zinc-800 bg-zinc-950 px-2 py-1 text-[11px] text-white"
                />
                <button type="submit" className="rounded-lg bg-indigo-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-indigo-500">
                  Log
                </button>
              </div>
            </form>
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {gd.sessions.map((s: any) => (
                <div key={s.id} className="rounded-lg bg-zinc-900/70 px-3 py-2 text-xs space-y-1.5">
                  {editingSessionId === s.id ? (
                    <div className="space-y-1.5">
                      <div className="flex items-center gap-2">
                        <input
                          type="number"
                          min="0"
                          step="1"
                          value={editingSessionMinutes}
                          onChange={(e) => setEditingSessionMinutes(e.target.value)}
                          placeholder="Minutes"
                          className="w-24 rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-white"
                        />
                        <input
                          value={editingSessionNotes}
                          onChange={(e) => setEditingSessionNotes(e.target.value)}
                          placeholder="Notes"
                          className="flex-1 rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-white"
                        />
                      </div>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => handleSaveSessionEdit(s.id)}
                          className="rounded bg-indigo-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-indigo-500"
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingSessionId(null)}
                          className="rounded border border-zinc-700 px-2 py-1 text-[11px] text-zinc-300"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <div className="font-medium text-zinc-200">{s.is_active ? "Active Timer" : formatDurationFull(s.duration_seconds)}</div>
                        <div className="text-[11px] text-zinc-500">{formatDate(s.started_at)} · {s.source}{s.notes ? ` · ${s.notes}` : ""}</div>
                      </div>
                      {!s.is_active && (
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => {
                              setEditingSessionId(s.id);
                              setEditingSessionMinutes(String(Math.round((s.duration_seconds || 0) / 60)));
                              setEditingSessionNotes(s.notes || "");
                            }}
                            className="rounded p-1 text-zinc-400 hover:bg-zinc-800 hover:text-white"
                            title="Edit session"
                          >
                            <Edit3 className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteSession(s.id)}
                            className="rounded p-1 text-zinc-400 hover:bg-red-500/20 hover:text-red-300"
                            title="Delete session"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))}
              {gd.sessions.length === 0 && <p className="text-xs text-zinc-500">No sessions recorded yet.</p>}
            </div>
          </div>
        </div>
      )}

      {/* Technical Media Details (Jellyfin) */}
      {item.media_info && Object.keys(item.media_info).length > 0 && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Technical Media Information</h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            {item.media_info.resolution && <div className="rounded-lg bg-zinc-900/70 p-2.5"><div className="text-zinc-500">Resolution</div><div className="font-semibold text-white">{item.media_info.resolution}</div></div>}
            {item.media_info.video_codec && <div className="rounded-lg bg-zinc-900/70 p-2.5"><div className="text-zinc-500">Video Codec</div><div className="font-semibold text-white uppercase">{item.media_info.video_codec}</div></div>}
            {item.media_info.audio_codec && <div className="rounded-lg bg-zinc-900/70 p-2.5"><div className="text-zinc-500">Audio</div><div className="font-semibold text-white uppercase">{item.media_info.audio_codec} {item.media_info.audio_channels ? `(${item.media_info.audio_channels}ch)` : ""}</div></div>}
            {item.media_info.container && <div className="rounded-lg bg-zinc-900/70 p-2.5"><div className="text-zinc-500">Container</div><div className="font-semibold text-white uppercase">{item.media_info.container}</div></div>}
            {(item.media_info.hdr || item.media_info.dolby_vision) && <div className="rounded-lg bg-zinc-900/70 p-2.5"><div className="text-zinc-500">Dynamic Range</div><div className="font-semibold text-amber-300">{item.media_info.dolby_vision || item.media_info.hdr}</div></div>}
            {item.media_info.subtitle_languages?.length > 0 && <div className="rounded-lg bg-zinc-900/70 p-2.5"><div className="text-zinc-500">Subtitles</div><div className="font-semibold text-white uppercase">{item.media_info.subtitle_languages.join(", ")}</div></div>}
          </div>
        </div>
      )}

      {/* Seasons & Episodes (TV / Anime) */}
      {item.seasons && item.seasons.length > 0 && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
          <h2 className="text-sm font-semibold text-white">Seasons &amp; Episodes</h2>
          <div className="space-y-4">
            {item.seasons.map((s: any) => (
              <div key={s.id} className="space-y-2">
                <div className="text-xs font-semibold text-zinc-300">{s.title} ({s.episodes.length} episodes)</div>
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
                  {s.episodes.map((ep: any) => (
                    <div key={ep.id} className={`rounded-lg border p-3 text-xs space-y-1.5 ${ep.is_played ? "border-emerald-500/30 bg-emerald-500/5" : "border-zinc-800 bg-zinc-900/60"}`}>
                      <div className="flex justify-between font-medium text-zinc-200">
                        <span className="truncate">E{ep.episode_number} · {ep.title}</span>
                        <span className="text-[10px] text-zinc-400">{ep.is_played ? "Watched" : ep.completion_percent > 0 ? `${Math.round(ep.completion_percent)}%` : ""}</span>
                      </div>
                      {ep.completion_percent > 0 && !ep.is_played && (
                        <div className="h-1 w-full rounded-full bg-zinc-800 overflow-hidden">
                          <div className="h-full bg-indigo-500" style={{ width: `${Math.min(100, ep.completion_percent)}%` }} />
                        </div>
                      )}
                      {ep.runtime_seconds && <div className="text-[11px] text-zinc-500">{Math.round(ep.runtime_seconds / 60)}m</div>}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Manga / Comics Volume Browser */}
      {item.books && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-white">Books &amp; Volumes ({item.books.length})</h2>
              <p className="text-xs text-zinc-400">
                {item.books.filter((b: any) => b.completed).length} completed ·{" "}
                {item.books.filter((b: any) => !b.completed).length} remaining
              </p>
            </div>
            <button
              type="button"
              onClick={async () => {
                await apiFetch(`/read/series/${item.id}/reading-list`, {
                  method: "POST",
                  body: JSON.stringify({ in_reading_list: !item.in_reading_list }),
                });
                void invalidateLibraryViews(qc);
              }}
              className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
            >
              {item.in_reading_list ? "Remove from Reading List" : "Add to Reading List"}
            </button>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
            {item.books.map((b: any) => (
              <button
                key={b.id}
                onClick={() => toggleBookCompleted(b.id, b.completed)}
                className={`overflow-hidden rounded-xl border text-left transition ${
                  b.completed
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                    : "border-zinc-800 bg-zinc-900/60 text-zinc-300 hover:border-zinc-700"
                }`}
              >
                {b.cover_url && (
                  <div
                    className="h-28 w-full bg-cover bg-center border-b border-zinc-800/60"
                    style={{ backgroundImage: `url(${resolveMediaUrl(b.cover_url)})` }}
                  />
                )}
                <div className="p-2.5">
                  <div className="text-xs font-semibold truncate">{b.title}</div>
                  <div className="mt-1 text-[11px] text-zinc-400">{b.page_count} pages</div>
                  <div className="mt-1.5 text-[10px] font-medium uppercase">
                    {b.completed ? "Completed" : b.current_page > 0 ? `Page ${b.current_page}` : b.progress_known ? "Unread" : "Progress unavailable"}
                  </div>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Steam Achievements */}
      {gd?.achievements && gd.achievements.length > 0 && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Trophy className="h-4 w-4 text-amber-400" /> Achievements ({gd.achievements.filter((a: any) => a.is_unlocked).length}/{gd.achievements.length})
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2.5 max-h-64 overflow-y-auto">
            {gd.achievements.map((a: any) => (
              <div
                key={a.id}
                className={`rounded-xl border p-3 text-xs ${
                  a.is_unlocked ? "border-amber-500/30 bg-amber-500/10 text-amber-100" : "border-zinc-800 bg-zinc-900/50 text-zinc-500"
                }`}
              >
                <div className="font-semibold truncate">{a.name}</div>
                {a.description && <div className="mt-0.5 text-[11px] opacity-80 line-clamp-2">{a.description}</div>}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Personal Rating & Review */}
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Star className="h-4 w-4 text-amber-400" /> Personal Rating
          </h2>
          <div className="flex items-center gap-3">
            <span className="text-2xl font-bold text-amber-400">{item.rating !== null && item.rating !== undefined ? `${item.rating}/10` : "Unrated"}</span>
            <input
              type="number"
              step="0.1"
              min="0"
              max="10"
              value={ratingInput}
              onChange={(e) => setRatingInput(e.target.value)}
              placeholder="0 - 10"
              className="w-24 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white"
            />
            <button onClick={handleSaveRating} className="rounded-lg bg-zinc-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-700">
              Save
            </button>
          </div>
        </div>

        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Notes & Review</h2>
          {item.review?.body && <p className="text-xs text-zinc-300 bg-zinc-900/60 p-3 rounded-lg">{item.review.body}</p>}
          <div className="flex gap-2">
            <input
              value={reviewBody}
              onChange={(e) => setReviewBody(e.target.value)}
              placeholder="Write your personal thoughts or review..."
              className="flex-1 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white"
            />
            <button onClick={handleSaveReview} className="rounded-lg bg-zinc-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-700">
              Save
            </button>
          </div>
        </div>
      </div>

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm overflow-y-auto">
          <form onSubmit={saveEdit} className="w-full max-w-2xl rounded-2xl border border-zinc-800 bg-zinc-950 p-6 space-y-3 my-8">
            <h2 className="text-lg font-semibold text-white">Universal Metadata Editor</h2>
            <p className="text-xs text-zinc-400">Edits are saved as local overrides and preserved across future provider syncs.</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Title</label>
                <input required value={editTitle} onChange={(e) => setEditTitle(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Original Title</label>
                <input value={editOriginalTitle} onChange={(e) => setEditOriginalTitle(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Status</label>
                <select value={editStatus} onChange={(e) => setEditStatus(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white">
                  <option value="unspecified">Unspecified</option>
                  <option value="unknown">Progress unknown</option>
                  <option value="unread">Unread</option>
                  <option value="not_played">Not Played</option>
                  <option value="playing">Playing</option>
                  <option value="replaying">Replaying</option>
                  <option value="completed">Completed</option>
                  <option value="100_completed">100% Completed</option>
                  <option value="on_hold">On Hold</option>
                  <option value="dropped">Dropped</option>
                  <option value="backlog">Backlog</option>
                  <option value="wishlist">Wishlist</option>
                  <option value="watching">Watching</option>
                  <option value="plan_to_watch">Plan to Watch</option>
                  <option value="reading">Reading</option>
                  <option value="plan_to_read">Plan to Read</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Release Date</label>
                <input value={editReleaseDate} onChange={(e) => setEditReleaseDate(e.target.value)} placeholder="YYYY-MM-DD" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Developer</label>
                <input value={editDeveloper} onChange={(e) => setEditDeveloper(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Publisher</label>
                <input value={editPublisher} onChange={(e) => setEditPublisher(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Author</label>
                <input value={editAuthor} onChange={(e) => setEditAuthor(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Artist</label>
                <input value={editArtist} onChange={(e) => setEditArtist(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Genres (comma-separated)</label>
                <input value={editGenres} onChange={(e) => setEditGenres(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Tags (comma-separated)</label>
                <input value={editTags} onChange={(e) => setEditTags(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white" />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Description</label>
              <textarea rows={3} value={editDesc} onChange={(e) => setEditDesc(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-white" />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditing(false)} className="rounded-lg px-4 py-2 text-xs text-zinc-400">Cancel</button>
              <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white">Save Overrides</button>
            </div>
          </form>
        </div>
      )}

      {fullscreenArt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-6" onClick={() => setFullscreenArt(null)}>
          <button className="absolute top-5 right-5 rounded-full bg-zinc-900 p-2 text-white"><X className="h-5 w-5" /></button>
          <img src={fullscreenArt} alt="Artwork preview" className="max-h-full max-w-full rounded-xl shadow-2xl" />
        </div>
      )}
    </div>
  );
};
