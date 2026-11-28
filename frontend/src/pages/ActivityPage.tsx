import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Activity, Clock, Plus, Trash2, Edit3 } from "lucide-react";
import { apiFetch } from "../lib/api";
import { formatDate, formatDurationFull } from "../lib/format";

export const ActivityPage: React.FC = () => {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [mediaFilter, setMediaFilter] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [title, setTitle] = useState("");
  const [occurredAt, setOccurredAt] = useState(new Date().toISOString().slice(0, 16));
  const [hours, setHours] = useState("");
  const [notes, setNotes] = useState("");

  const [editing, setEditing] = useState<any | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editHours, setEditHours] = useState("");

  const { data: events, isLoading } = useQuery({
    queryKey: ["activity-timeline", mediaFilter],
    queryFn: () =>
      apiFetch<any[]>(`/activity?limit=150${mediaFilter ? `&media_type=${mediaFilter}` : ""}`),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const secs = Math.round((parseFloat(hours) || 0) * 3600);
    await apiFetch("/activity", {
      method: "POST",
      body: JSON.stringify({
        title,
        occurred_at: new Date(occurredAt).toISOString(),
        duration_seconds: secs > 0 ? secs : null,
        notes: notes || null,
      }),
    });
    setTitle("");
    setHours("");
    setNotes("");
    setShowAdd(false);
    qc.invalidateQueries({ queryKey: ["activity-timeline"] });
    qc.invalidateQueries({ queryKey: ["calendar"] });
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    const secs = Math.round((parseFloat(editHours) || 0) * 3600);
    await apiFetch(`/activity/${editing.id}`, {
      method: "PATCH",
      body: JSON.stringify({
        title: editTitle,
        duration_seconds: editHours ? secs : editing.duration_seconds,
      }),
    });
    setEditing(null);
    qc.invalidateQueries({ queryKey: ["activity-timeline"] });
  };

  const handleDelete = async (id: string) => {
    await apiFetch(`/activity/${id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["activity-timeline"] });
    qc.invalidateQueries({ queryKey: ["calendar"] });
  };

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Unified Activity Timeline</h1>
          <p className="text-xs text-zinc-400">Gaming, watching, and reading events with explicit provenance. Deleted imported events stay suppressed.</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={mediaFilter}
            onChange={(e) => setMediaFilter(e.target.value)}
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-200"
          >
            <option value="">All Media Types</option>
            <option value="game">Games</option>
            <option value="movie">Movies</option>
            <option value="tv_show">TV Shows</option>
            <option value="anime">Anime</option>
            <option value="manga">Manga</option>
            <option value="comic">Comics</option>
          </select>
          <button
            onClick={() => setShowAdd(true)}
            className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
          >
            <Plus className="h-3.5 w-3.5" /> Record Activity
          </button>
        </div>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-16 animate-pulse rounded-xl bg-zinc-900 border border-zinc-800" />
          ))}
        </div>
      ) : (
        <div className="space-y-2.5">
          {(events || []).map((ev) => (
            <div
              key={ev.id}
              className="flex items-center justify-between rounded-xl border border-zinc-800/80 bg-[#111115] px-4 py-3 transition hover:border-zinc-700"
            >
              <div
                onClick={() => ev.item && navigate(`/item/${ev.item.id}`)}
                className={`flex items-center gap-3 min-w-0 ${ev.item ? "cursor-pointer" : ""}`}
              >
                <div className="rounded-lg bg-indigo-500/15 p-2 text-indigo-400">
                  <Activity className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-white">{ev.title}</div>
                  <div className="flex items-center gap-2 text-[11px] text-zinc-500">
                    <span className="uppercase">{ev.source_provider}</span>
                    <span>·</span>
                    <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-zinc-300">{ev.provenance}</span>
                    {ev.duration_seconds ? (
                      <span className="flex items-center gap-1 text-zinc-400">
                        · <Clock className="h-3 w-3" /> {formatDurationFull(ev.duration_seconds)}
                      </span>
                    ) : null}
                  </div>
                </div>
              </div>
              <div className="ml-4 flex items-center gap-2 shrink-0">
                <span className="text-xs text-zinc-400 mr-2">{formatDate(ev.occurred_at)}</span>
                <button
                  onClick={() => {
                    setEditing(ev);
                    setEditTitle(ev.title);
                    setEditHours(ev.duration_seconds ? String((ev.duration_seconds / 3600).toFixed(2)) : "");
                  }}
                  className="rounded p-1.5 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200"
                  title="Edit activity"
                >
                  <Edit3 className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() => handleDelete(ev.id)}
                  className="rounded p-1.5 text-zinc-500 hover:bg-zinc-800 hover:text-rose-400"
                  title="Delete activity"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
          {(!events || events.length === 0) && (
            <div className="rounded-2xl border border-dashed border-zinc-800 p-10 text-center text-sm text-zinc-500">
              No activity recorded yet.
            </div>
          )}
        </div>
      )}

      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
          <form onSubmit={handleCreate} className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <h2 className="text-base font-semibold text-white">Record Historical Activity</h2>
            <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Title (e.g. Finished Dune)" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
            <input type="datetime-local" required value={occurredAt} onChange={(e) => setOccurredAt(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
            <input type="number" step="0.25" min="0" value={hours} onChange={(e) => setHours(e.target.value)} placeholder="Duration in hours (optional)" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
            <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Notes (optional)" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowAdd(false)} className="px-4 py-2 text-xs text-zinc-400">Cancel</button>
              <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white">Save</button>
            </div>
          </form>
        </div>
      )}

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
          <form onSubmit={handleSaveEdit} className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <h2 className="text-base font-semibold text-white">Edit Activity</h2>
            <input required value={editTitle} onChange={(e) => setEditTitle(e.target.value)} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
            <input type="number" step="0.25" min="0" value={editHours} onChange={(e) => setEditHours(e.target.value)} placeholder="Duration in hours" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setEditing(null)} className="px-4 py-2 text-xs text-zinc-400">Cancel</button>
              <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white">Update</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
