import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Activity, Clock } from "lucide-react";
import { apiFetch } from "../lib/api";
import { formatDate, formatDurationFull } from "../lib/format";

export const ActivityPage: React.FC = () => {
  const navigate = useNavigate();
  const [mediaFilter, setMediaFilter] = useState("");

  const { data: events, isLoading } = useQuery({
    queryKey: ["activity-timeline", mediaFilter],
    queryFn: () =>
      apiFetch<any[]>(`/activity?limit=100${mediaFilter ? `&media_type=${mediaFilter}` : ""}`),
  });

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Unified Activity Timeline</h1>
          <p className="text-xs text-zinc-400">Gaming, watching, and reading events with explicit provenance.</p>
        </div>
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
              onClick={() => ev.item && navigate(`/item/${ev.item.id}`)}
              className="flex cursor-pointer items-center justify-between rounded-xl border border-zinc-800/80 bg-[#111115] px-4 py-3 transition hover:border-zinc-700"
            >
              <div className="flex items-center gap-3 min-w-0">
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
              <span className="ml-4 shrink-0 text-xs text-zinc-400">{formatDate(ev.occurred_at)}</span>
            </div>
          ))}
          {(!events || events.length === 0) && (
            <div className="rounded-2xl border border-dashed border-zinc-800 p-10 text-center text-sm text-zinc-500">
              No activity events recorded yet.
            </div>
          )}
        </div>
      )}
    </div>
  );
};
