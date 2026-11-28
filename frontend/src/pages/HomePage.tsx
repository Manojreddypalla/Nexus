import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Gamepad2, Film, BookOpen, Activity, SlidersHorizontal, Clock, Heart, Plug } from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { apiFetch } from "../lib/api";
import { formatHours, formatDate } from "../lib/format";

const DEFAULT_WIDGETS = [
  { id: "gaming_summary", label: "Gaming Overview", visible: true },
  { id: "jellyfin_summary", label: "Jellyfin / Watch Overview", visible: true },
  { id: "komga_summary", label: "Komga / Reading Overview", visible: true },
  { id: "activity_chart", label: "Entertainment Breakdown Chart", visible: true },
  { id: "most_played", label: "Most Played Games", visible: true },
  { id: "recent_activity", label: "Recent Activity", visible: true },
  { id: "providers_status", label: "Connected Services", visible: true },
];

export const HomePage: React.FC = () => {
  const navigate = useNavigate();
  const [customizing, setCustomizing] = useState(false);
  const [widgets, setWidgets] = useState(DEFAULT_WIDGETS);

  const { data: dash, isLoading } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => apiFetch("/analytics/dashboard"),
  });

  const { data: activity } = useQuery({
    queryKey: ["activity-recent"],
    queryFn: () => apiFetch<any[]>("/activity?limit=6"),
  });

  const isVisible = (id: string) => widgets.find((w) => w.id === id)?.visible ?? true;

  const toggleWidget = (id: string) => {
    setWidgets((prev) => prev.map((w) => (w.id === id ? { ...w, visible: !w.visible } : w)));
  };

  if (isLoading || !dash) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="h-8 w-48 rounded bg-zinc-800" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-36 rounded-2xl bg-zinc-900 border border-zinc-800" />
          ))}
        </div>
      </div>
    );
  }

  const chartData = [
    {
      name: "Gaming",
      hours: Math.round((dash.gaming.total_playtime_seconds || 0) / 3600),
    },
    {
      name: "Watching (Est+Rec)",
      hours: Math.round(((dash.watching.recorded_watch_seconds || 0) + (dash.watching.estimated_watch_seconds || 0)) / 3600),
    },
    {
      name: "Reading (Rec)",
      hours: Math.round((dash.reading.recorded_reading_seconds || 0) / 3600),
    },
  ];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Welcome back to Nexus</h1>
          <p className="text-sm text-zinc-400">Your unified gaming, watching, and reading command center.</p>
        </div>
        <button
          onClick={() => setCustomizing((c) => !c)}
          className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-300 hover:bg-zinc-800"
        >
          <SlidersHorizontal className="h-3.5 w-3.5" />
          Customize Widgets
        </button>
      </div>

      {customizing && (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/70 p-4">
          <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">Visible Dashboard Widgets</div>
          <div className="flex flex-wrap gap-2">
            {widgets.map((w) => (
              <button
                key={w.id}
                onClick={() => toggleWidget(w.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition ${
                  w.visible ? "border-indigo-500/40 bg-indigo-500/15 text-indigo-300" : "border-zinc-800 bg-zinc-950 text-zinc-500"
                }`}
              >
                {w.label}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {isVisible("gaming_summary") && (
          <div
            onClick={() => navigate("/gaming/all")}
            className="cursor-pointer rounded-2xl border border-zinc-800/80 bg-[#111115] p-5 transition hover:border-indigo-500/40"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">PC Gaming</span>
              <Gamepad2 className="h-4 w-4 text-indigo-400" />
            </div>
            <div className="mt-3 text-3xl font-bold text-white">{formatHours(dash.gaming.total_playtime_seconds)}</div>
            <div className="mt-2 flex flex-wrap gap-3 text-xs text-zinc-400">
              <span>{dash.gaming.total_games} Games</span>
              <span>· {dash.gaming.currently_playing} Playing</span>
              <span>· {dash.gaming.completed} Completed</span>
            </div>
          </div>
        )}

        {isVisible("jellyfin_summary") && (
          <div
            onClick={() => navigate("/watch/movies")}
            className="cursor-pointer rounded-2xl border border-zinc-800/80 bg-[#111115] p-5 transition hover:border-emerald-500/40"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">Jellyfin / Watch</span>
              <Film className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="mt-3 text-3xl font-bold text-white">{dash.watching.total_movies + dash.watching.total_shows} Titles</div>
            <div className="mt-2 flex flex-wrap gap-3 text-xs text-zinc-400">
              <span>{dash.watching.movies_watched}/{dash.watching.total_movies} Movies Watched</span>
              <span>· {dash.watching.total_shows} Series</span>
            </div>
          </div>
        )}

        {isVisible("komga_summary") && (
          <div
            onClick={() => navigate("/read/manga")}
            className="cursor-pointer rounded-2xl border border-zinc-800/80 bg-[#111115] p-5 transition hover:border-amber-500/40"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">Komga / Reading</span>
              <BookOpen className="h-4 w-4 text-amber-400" />
            </div>
            <div className="mt-3 text-3xl font-bold text-white">{dash.reading.books_completed} Volumes Read</div>
            <div className="mt-2 flex flex-wrap gap-3 text-xs text-zinc-400">
              <span>{dash.reading.total_manga} Manga</span>
              <span>· {dash.reading.total_comics} Comics</span>
              <span>· {dash.reading.currently_reading} Reading</span>
            </div>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {isVisible("activity_chart") && (
          <div className="rounded-2xl border border-zinc-800/80 bg-[#111115] p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Hours by Medium</h2>
              <span className="text-[11px] text-zinc-500">Imported + Recorded</span>
            </div>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <XAxis dataKey="name" stroke="#71717a" fontSize={12} />
                  <YAxis stroke="#71717a" fontSize={12} />
                  <Tooltip contentStyle={{ backgroundColor: "#18181f", borderColor: "#27272a", borderRadius: 8 }} />
                  <Bar dataKey="hours" fill="#6366f1" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {isVisible("most_played") && (
          <div className="rounded-2xl border border-zinc-800/80 bg-[#111115] p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Most Played Games</h2>
              <Clock className="h-4 w-4 text-zinc-500" />
            </div>
            <div className="space-y-3">
              {dash.gaming.most_played.map((g: any) => (
                <div
                  key={g.id}
                  onClick={() => navigate(`/item/${g.id}`)}
                  className="flex cursor-pointer items-center justify-between rounded-xl border border-zinc-800/60 bg-zinc-900/50 px-3.5 py-2.5 hover:border-zinc-700"
                >
                  <span className="text-sm font-medium text-zinc-200">{g.title}</span>
                  <span className="text-xs font-semibold text-indigo-400">{formatHours(g.effective_playtime_seconds)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {isVisible("recent_activity") && (
          <div className="rounded-2xl border border-zinc-800/80 bg-[#111115] p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Recent Entertainment Activity</h2>
              <Activity className="h-4 w-4 text-zinc-500" />
            </div>
            <div className="space-y-2.5">
              {(activity || []).map((ev) => (
                <div key={ev.id} className="flex items-center justify-between rounded-lg border border-zinc-800/50 bg-zinc-900/40 px-3 py-2 text-xs">
                  <div className="min-w-0">
                    <div className="truncate font-medium text-zinc-200">{ev.title}</div>
                    <div className="text-[11px] text-zinc-500">
                      {ev.source_provider} · {ev.provenance}
                    </div>
                  </div>
                  <span className="ml-3 shrink-0 text-zinc-500">{formatDate(ev.occurred_at)}</span>
                </div>
              ))}
              {(!activity || activity.length === 0) && <p className="text-xs text-zinc-500">No recorded activity yet.</p>}
            </div>
          </div>
        )}

        {isVisible("providers_status") && (
          <div className="rounded-2xl border border-zinc-800/80 bg-[#111115] p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Connected Services</h2>
              <Plug className="h-4 w-4 text-zinc-500" />
            </div>
            <div className="space-y-2.5">
              {dash.providers.map((p: any) => (
                <div key={p.id} className="flex items-center justify-between rounded-lg border border-zinc-800/60 bg-zinc-900/40 px-3 py-2.5 text-xs">
                  <div>
                    <div className="font-medium text-zinc-200">{p.name}</div>
                    <div className="text-[11px] text-zinc-500 uppercase">{p.provider_type}</div>
                  </div>
                  <span className={`rounded-full px-2 py-0.5 text-[11px] ${p.is_disconnected ? "bg-zinc-800 text-zinc-400" : "bg-emerald-500/15 text-emerald-400"}`}>
                    {p.is_disconnected ? "Disconnected" : p.last_sync_status || "Configured"}
                  </span>
                </div>
              ))}
              {dash.providers.length === 0 && (
                <div className="rounded-xl border border-dashed border-zinc-800 p-4 text-center text-xs text-zinc-400">
                  No external providers connected yet. Running with local + Demo Mode library.{" "}
                  <button onClick={() => navigate("/system/integrations")} className="text-indigo-400 underline">
                    Configure Integrations
                  </button>
                </div>
              )}
              <div className="flex items-center gap-2 pt-2 text-xs text-zinc-400">
                <Heart className="h-3.5 w-3.5 text-rose-400" />
                <span>{dash.favorites_count} Favorite items across all media</span>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
