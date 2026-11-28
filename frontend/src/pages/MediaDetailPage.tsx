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
} from "lucide-react";
import { apiFetch } from "../lib/api";
import { formatHours, formatDurationFull, formatDate, getCoverGradient, mediaTypeLabel } from "../lib/format";

export const MediaDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [editing, setEditing] = useState(false);
  const [editTitle, setEditTitle] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editStatus, setEditStatus] = useState("");
  const [fullscreenArt, setFullscreenArt] = useState<string | null>(null);
  const [adjHours, setAdjHours] = useState("");
  const [adjReason, setAdjReason] = useState("External / pre-Steam playtime");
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
    setEditTitle(item.title);
    setEditDesc(item.description || "");
    setEditStatus(item.status);
    setEditing(true);
  };

  const saveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch(`/library/${item.id}`, {
      method: "PATCH",
      body: JSON.stringify({ title: editTitle, description: editDesc, status: editStatus }),
    });
    setEditing(false);
    qc.invalidateQueries({ queryKey: ["item", id] });
  };

  const toggleFavorite = async () => {
    await apiFetch(`/library/${item.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_favorite: !item.is_favorite }),
    });
    qc.invalidateQueries({ queryKey: ["item", id] });
  };

  const handleArtworkUpload = async (file: File, kind: string = "cover") => {
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("file", file);
    await apiFetch(`/artwork/upload/${item.id}`, { method: "POST", body: fd });
    qc.invalidateQueries({ queryKey: ["item", id] });
  };

  const handleStartTimer = async () => {
    await apiFetch(`/games/${item.id}/sessions/start`, { method: "POST", body: JSON.stringify({}) });
    qc.invalidateQueries({ queryKey: ["item", id] });
  };

  const handleStopTimer = async (sessionId: string) => {
    await apiFetch(`/games/${item.id}/sessions/${sessionId}/stop`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["item", id] });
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
    qc.invalidateQueries({ queryKey: ["item", id] });
  };

  const handleSaveRating = async () => {
    const score = parseFloat(ratingInput);
    if (isNaN(score) || score < 0 || score > 10) return;
    await apiFetch(`/library/${item.id}/rating`, { method: "PUT", body: JSON.stringify({ score }) });
    qc.invalidateQueries({ queryKey: ["item", id] });
  };

  const handleSaveReview = async () => {
    await apiFetch(`/library/${item.id}/review`, { method: "PUT", body: JSON.stringify({ body: reviewBody }) });
    qc.invalidateQueries({ queryKey: ["item", id] });
  };

  const toggleBookCompleted = async (bookId: string, current: boolean) => {
    await apiFetch(`/read/${item.id}/progress`, {
      method: "PUT",
      body: JSON.stringify({ book_id: bookId, completed: !current }),
    });
    qc.invalidateQueries({ queryKey: ["item", id] });
  };

  const handleRestoreField = async (fieldName: string) => {
    await apiFetch(`/library/${item.id}/restore-field?field_name=${encodeURIComponent(fieldName)}`, {
      method: "POST",
    });
    qc.invalidateQueries({ queryKey: ["item", id] });
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <button onClick={() => navigate(-1)} className="flex items-center gap-1.5 text-xs text-zinc-400 hover:text-white">
        <ArrowLeft className="h-3.5 w-3.5" /> Back
      </button>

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
              <span className="rounded-md bg-zinc-800/90 px-2 py-0.5 text-zinc-300 capitalize">{item.status.replace(/_/g, " ")}</span>
              {item.is_demo && <span className="rounded-md bg-amber-500/15 px-2 py-0.5 text-amber-300">Demo Item</span>}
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
          </div>

          <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
            <h2 className="text-sm font-semibold text-white">Recent Sessions</h2>
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {gd.sessions.map((s: any) => (
                <div key={s.id} className="flex items-center justify-between rounded-lg bg-zinc-900/70 px-3 py-2 text-xs">
                  <div>
                    <div className="font-medium text-zinc-200">{s.is_active ? "Active Timer" : formatDurationFull(s.duration_seconds)}</div>
                    <div className="text-[11px] text-zinc-500">{formatDate(s.started_at)} · {s.source}</div>
                  </div>
                </div>
              ))}
              {gd.sessions.length === 0 && <p className="text-xs text-zinc-500">No sessions recorded yet.</p>}
            </div>
          </div>
        </div>
      )}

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
                <RotateCcw className="h-3 w-3" /> Restore {f}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Manga / Comics Volume Browser */}
      {item.books && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
          <h2 className="text-sm font-semibold text-white">Volumes & Books ({item.books.length})</h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
            {item.books.map((b: any) => (
              <button
                key={b.id}
                onClick={() => toggleBookCompleted(b.id, b.completed)}
                className={`rounded-xl border p-3 text-left transition ${
                  b.completed
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                    : "border-zinc-800 bg-zinc-900/60 text-zinc-300 hover:border-zinc-700"
                }`}
              >
                <div className="text-xs font-semibold truncate">{b.title}</div>
                <div className="mt-1 text-[11px] text-zinc-400">{b.page_count} pages</div>
                <div className="mt-2 text-[10px] font-medium uppercase">
                  {b.completed ? "Completed" : b.current_page > 0 ? `Page ${b.current_page}` : "Unread"}
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Seasons & Episodes (TV / Anime) */}
      {item.seasons && item.seasons.length > 0 && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
          <h2 className="text-sm font-semibold text-white">Seasons & Episodes</h2>
          <div className="space-y-4">
            {item.seasons.map((s: any) => (
              <div key={s.id} className="space-y-2">
                <div className="text-xs font-semibold text-zinc-300">{s.title}</div>
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
                  {s.episodes.map((ep: any) => (
                    <div key={ep.id} className="rounded-lg border border-zinc-800 bg-zinc-900/60 px-3 py-2 text-xs">
                      <div className="font-medium text-zinc-200">E{ep.episode_number} · {ep.title}</div>
                      {ep.runtime_seconds && <div className="text-[11px] text-zinc-500">{Math.round(ep.runtime_seconds / 60)}m</div>}
                    </div>
                  ))}
                </div>
              </div>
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
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <form onSubmit={saveEdit} className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <h2 className="text-lg font-semibold text-white">Edit Local Metadata</h2>
            <p className="text-xs text-zinc-400">Local edits are stored as overrides and will never be overwritten by provider syncs.</p>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Title</label>
              <input value={editTitle} onChange={(e) => setEditTitle(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Status</label>
              <input value={editStatus} onChange={(e) => setEditStatus(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Description</label>
              <textarea rows={4} value={editDesc} onChange={(e) => setEditDesc(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" />
            </div>
            <div className="flex justify-end gap-2">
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
