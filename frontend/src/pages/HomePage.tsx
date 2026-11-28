import React, { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  Gamepad2,
  Film,
  BookOpen,
  Activity,
  SlidersHorizontal,
  Clock,
  Heart,
  Plug,
  ArrowUp,
  ArrowDown,
  RotateCcw,
  Play,
} from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts";
import { apiFetch } from "../lib/api";
import { formatHours, formatDate, formatDurationFull } from "../lib/format";

const DEFAULT_WIDGETS = [
  { id: "gaming_summary", label: "Gaming Overview", visible: true },
  { id: "jellyfin_summary", label: "Jellyfin / Watch Overview", visible: true },
  { id: "komga_summary", label: "Komga / Reading Overview", visible: true },
  { id: "activity_chart", label: "Recorded Dated Activity", visible: true },
  { id: "most_played", label: "Most Played Games", visible: true },
  { id: "recent_activity", label: "Recent Activity", visible: true },
  { id: "providers_status", label: "Connected Services", visible: true },
];

export const HomePage: React.FC = () => {
  const navigate = useNavigate();
  const [customizing, setCustomizing] = useState(false);
  const [widgets, setWidgets] = useState(DEFAULT_WIDGETS);
  const [activityDays, setActivityDays] = useState<number>(30);

  const { data: prefs } = useQuery({
    queryKey: ["preferences"],
    queryFn: () => apiFetch<any>("/system/preferences"),
  });

  useEffect(() => {
    if (prefs?.dashboard_widgets && prefs.dashboard_widgets.length > 0) {
      setWidgets(prefs.dashboard_widgets);
    }
  }, [prefs]);

  const { data: dash, isLoading } = useQuery({
    queryKey: ["dashboard", activityDays],
    queryFn: () => apiFetch<any>(`/analytics/dashboard?activity_days=${activityDays}`),
  });

  const { data: activity } = useQuery({
    queryKey: ["activity-recent"],
    queryFn: () => apiFetch<any[]>("/activity?limit=6"),
  });

  const { data: activeSessions } = useQuery({
    queryKey: ["jf-active-sessions"],
    queryFn: () => apiFetch<any[]>("/providers/jellyfin/active-sessions"),
    refetchInterval: 30000,
  });

  const persistWidgets = async (next: typeof DEFAULT_WIDGETS) => {
    setWidgets(next);
    await apiFetch("/system/preferences", {
      method: "PATCH",
      body: JSON.stringify({ dashboard_widgets: next }),
    });
  };

  const toggleWidget = (id: string) => {
    persistWidgets(widgets.map((w) => (w.id === id ? { ...w, visible: !w.visible } : w)));
  };

  const moveWidget = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= widgets.length) return;
    const copy = [...widgets];
    const [item] = copy.splice(idx, 1);
    copy.splice(target, 0, item);
    persistWidgets(copy);
  };

  const isVisible = (id: string) => widgets.find((w) => w.id === id)?.visible ?? true;

  if (isLoading || !dash) {
    return (
      <div className="space-y-6 animate-pulse max-w-7xl mx-auto">
        <div className="h-8 w-48 rounded bg-zinc-800" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-36 rounded-2xl bg-zinc-900 border border-zinc-800" />
          ))}
        </div>
      </div>
    );
  }

  const activitySeries = dash.recorded_activity_series || [];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Nexus Dashboard</h1>
          <p className="text-sm text-zinc-400">Unified personal gaming, watching, and reading command center.</p>
        </div>
        <button
          onClick={() => setCustomizing((c) => !c)}
          className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-300 hover:bg-zinc-800"
        >
          <SlidersHorizontal className="h-3.5 w-3.5" />
          Customize Widgets
        </button>
      </div>

      {activeSessions && activeSessions.length > 0 && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Play className="h-4 w-4 text-emerald-400 fill-emerald-400" />
            <div className="text-xs">
              <div className="font-semibold text-emerald-200">
                Now Watching on {activeSessions[0].server_name}: {activeSessions[0].series_name ? `${activeSessions[0].series_name} — ` : ""}
                {activeSessions[0].title}
              </div>
              <div className="text-emerald-300/80">
                {activeSessions[0].is_paused ? "Paused" : "Playing"} on {activeSessions[0].device_name || activeSessions[0].client}
              </div>
            </div>
          </div>
        </div>
      )}

      {customizing && (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/70 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">Dashboard Widgets</span>
            <button
              onClick={() => persistWidgets(DEFAULT_WIDGETS)}
              className="flex items-center gap-1 text-xs text-zinc-400 hover:text-white"
            >
              <RotateCcw className="h-3 w-3" /> Restore Default Layout
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {widgets.map((w, idx) => (
              <div key={w.id} className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-xs">
                <button onClick={() => toggleWidget(w.id)} className={w.visible ? "text-indigo-300 font-medium" : "text-zinc-500 line-through"}>
                  {w.label}
                </button>
                <div className="flex gap-1">
                  <button onClick={() => moveWidget(idx, -1)} className="p-1 text-zinc-500 hover:text-white"><ArrowUp className="h-3 w-3" /></button>
                  <button onClick={() => moveWidget(idx, 1)} className="p-1 text-zinc-500 hover:text-white"><ArrowDown className="h-3 w-3" /></button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {isVisible("gaming_summary") && (
          <div
            onClick={() => navigate("/gaming/all")}
            className="cursor-pointer rounded-2xl border border-white/[0.08] bg-gradient-to-br from-[#15151e] to-[#0f0f14] p-5 shadow-lg shadow-black/30 transition hover:border-indigo-500/40"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">PC Gaming</span>
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-indigo-500/15 text-indigo-400">
                <Gamepad2 className="h-4 w-4" />
              </div>
            </div>
            {dash.gaming.total_games === 0 ? (
              <p className="mt-3 text-xs text-zinc-500">Your gaming library is empty. Add a game or connect Steam.</p>
            ) : (
              <>
                <div className="mt-2.5 text-3xl font-bold tracking-tight text-white">{formatDurationFull(dash.gaming.total_playtime_seconds)}</div>
                <div className="mt-1 text-[11px] text-zinc-500">
                  Steam {formatHours(dash.gaming.steam_playtime_seconds)} · Manual {formatHours(dash.gaming.manual_sessions_seconds)}
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5 text-[11px] text-zinc-300">
                  <span className="rounded-full bg-white/[0.05] px-2.5 py-0.5">{dash.gaming.total_games} Games</span>
                  <span className="rounded-full bg-white/[0.05] px-2.5 py-0.5">{dash.gaming.previously_played ?? 0} Played</span>
                  <span className="rounded-full bg-indigo-500/15 text-indigo-300 px-2.5 py-0.5">{dash.gaming.currently_playing} Playing</span>
                  <span className="rounded-full bg-emerald-500/15 text-emerald-300 px-2.5 py-0.5">{dash.gaming.completed} Done</span>
                </div>
              </>
            )}
          </div>
        )}

        {isVisible("jellyfin_summary") && (
          <div
            onClick={() => navigate("/watch/all")}
            className="cursor-pointer rounded-2xl border border-white/[0.08] bg-gradient-to-br from-[#131918] to-[#0f0f14] p-5 shadow-lg shadow-black/30 transition hover:border-emerald-500/40"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">Jellyfin / Watch</span>
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-400">
                <Film className="h-4 w-4" />
              </div>
            </div>
            {dash.watching.total_movies + dash.watching.total_shows === 0 ? (
              <p className="mt-3 text-xs text-zinc-500">No Jellyfin media synced yet. Configure your server in Integrations.</p>
            ) : (
              <>
                <div className="mt-2.5 text-3xl font-bold tracking-tight text-white">{dash.watching.total_movies + dash.watching.total_shows} Titles</div>
                <div className="mt-3 flex flex-wrap gap-1.5 text-[11px] text-zinc-300">
                  <span className="rounded-full bg-white/[0.05] px-2.5 py-0.5">{dash.watching.movies_watched}/{dash.watching.total_movies} Movies Watched</span>
                  <span className="rounded-full bg-emerald-500/15 text-emerald-300 px-2.5 py-0.5">{dash.watching.total_shows} Series</span>
                </div>
              </>
            )}
          </div>
        )}

        {isVisible("komga_summary") && (
          <div
            onClick={() => navigate("/read/all")}
            className="cursor-pointer rounded-2xl border border-white/[0.08] bg-gradient-to-br from-[#191713] to-[#0f0f14] p-5 shadow-lg shadow-black/30 transition hover:border-amber-500/40"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">Komga / Reading</span>
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-amber-500/15 text-amber-400">
                <BookOpen className="h-4 w-4" />
              </div>
            </div>
            {dash.reading.total_manga + dash.reading.total_comics === 0 ? (
              <p className="mt-3 text-xs text-zinc-500">No Komga server connected. Connect your reading library.</p>
            ) : (
              <>
                <div className="mt-2.5 text-3xl font-bold tracking-tight text-white">{dash.reading.books_completed} Books Read</div>
                <div className="mt-3 flex flex-wrap gap-1.5 text-[11px] text-zinc-300">
                  <span className="rounded-full bg-white/[0.05] px-2.5 py-0.5">{dash.reading.total_manga + dash.reading.total_comics} Series</span>
                  <span className="rounded-full bg-amber-500/15 text-amber-300 px-2.5 py-0.5">{dash.reading.currently_reading} Reading</span>
                  <span className="rounded-full bg-white/[0.05] px-2.5 py-0.5">{dash.reading.total_books} Books</span>
                </div>
              </>
            )}
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {isVisible("activity_chart") && (
          <div className="rounded-2xl border border-zinc-800/80 bg-[#111115] p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-white">Recorded Dated Activity</h2>
                <span className="text-[11px] text-zinc-500">Only timestamped sessions &amp; deltas (no backfilled Steam history)</span>
              </div>
              <div className="flex rounded-lg border border-zinc-800 bg-zinc-900 p-0.5 text-[11px]">
                {[7, 30, 90, 365].map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => setActivityDays(d)}
                    className={`rounded px-2 py-0.5 ${activityDays === d ? "bg-indigo-600 text-white" : "text-zinc-400 hover:text-white"}`}
                  >
                    {d}d
                  </button>
                ))}
              </div>
            </div>
            {activitySeries.length > 0 ? (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={activitySeries}>
                    <XAxis dataKey="date" stroke="#71717a" fontSize={10} tickFormatter={(v) => String(v).slice(5)} />
                    <YAxis stroke="#71717a" fontSize={11} unit="m" />
                    <Tooltip contentStyle={{ backgroundColor: "#18181f", borderColor: "#27272a", borderRadius: 8 }} />
                    <Legend />
                    <Bar dataKey="gaming_minutes" name="Gaming (min)" stackId="a" fill="#6366f1" />
                    <Bar dataKey="watching_minutes" name="Watching (min)" stackId="a" fill="#10b981" />
                    <Bar dataKey="reading_minutes" name="Reading (min)" stackId="a" fill="#f59e0b" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="flex h-56 items-center justify-center rounded-xl border border-dashed border-zinc-800 text-center text-xs text-zinc-500 px-4">
                No dated activity recorded in the last {activityDays} days. Start a game timer, log a session, or watch/read to build your daily timeline.
              </div>
            )}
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
              {dash.gaming.most_played.length === 0 && (
                <p className="text-xs text-zinc-500 py-6 text-center">No games recorded yet.</p>
              )}
            </div>
          </div>
        )}
      </div>

        <div className="rounded-2xl border border-zinc-800/80 bg-[#111115] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Continue Watching &amp; Next Up</h2>
            <button onClick={() => navigate("/watch/continue")} className="text-xs text-indigo-400 hover:underline">View All</button>
          </div>
          <div className="space-y-2.5">
            {(dash.watching.continue_watching || []).map((q: any) => (
              <div
                key={q.id}
                onClick={() => q.library_item_id && navigate(`/item/${q.library_item_id}`)}
                className="flex cursor-pointer items-center justify-between rounded-xl border border-zinc-800/60 bg-zinc-900/50 px-3.5 py-2.5 hover:border-zinc-700"
              >
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-zinc-200">
                    {q.series_title ? `${q.series_title} · ` : ""}{q.title}
                  </div>
                  <div className="text-[11px] text-zinc-500">
                    {q.season_number != null ? `S${q.season_number}E${q.episode_number} · ` : ""}{Math.round(q.completion_percent || 0)}% watched
                  </div>
                </div>
                <span className="ml-3 shrink-0 text-xs font-semibold text-emerald-400">Resume</span>
              </div>
            ))}
            {(dash.watching.next_up || []).slice(0, 3).map((q: any) => (
              <div
                key={`nu-${q.id}`}
                onClick={() => q.library_item_id && navigate(`/item/${q.library_item_id}`)}
                className="flex cursor-pointer items-center justify-between rounded-xl border border-zinc-800/60 bg-zinc-900/50 px-3.5 py-2.5 hover:border-zinc-700"
              >
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-zinc-200">
                    {q.series_title ? `${q.series_title} · ` : ""}{q.title}
                  </div>
                  <div className="text-[11px] text-zinc-500">
                    Next Up {q.season_number != null ? `· S${q.season_number}E${q.episode_number}` : ""}
                  </div>
                </div>
                <span className="ml-3 shrink-0 text-xs text-indigo-400">Next Up</span>
              </div>
            ))}
            {(!dash.watching.continue_watching?.length && !dash.watching.next_up?.length) && (
              <p className="text-xs text-zinc-500 py-4 text-center">No resumable or Next Up items in Jellyfin.</p>
            )}
          </div>
        </div>

        {(dash.reading.continue_reading && dash.reading.continue_reading.length > 0) && (
          <div className="rounded-2xl border border-zinc-800/80 bg-[#111115] p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Continue Reading</h2>
              <button onClick={() => navigate("/read/continue")} className="text-xs text-amber-400 hover:underline">
                View All
              </button>
            </div>
            <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
              {dash.reading.continue_reading.slice(0, 4).map((r: any) => (
                <div
                  key={`${r.series_id}-${r.book_id}`}
                  onClick={() => navigate(`/item/${r.series_id}`)}
                  className="flex cursor-pointer items-center justify-between rounded-xl border border-zinc-800/60 bg-zinc-900/50 px-3.5 py-2.5 hover:border-zinc-700"
                >
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium text-zinc-200">{r.series_title}</div>
                    <div className="truncate text-[11px] text-zinc-500">
                      {r.book_title} · {r.is_partially_read ? `Page ${r.current_page}/${r.total_pages}` : "Next unread"}
                    </div>
                  </div>
                  <span className="ml-3 shrink-0 text-xs font-semibold text-amber-400">
                    {r.is_partially_read ? `${r.completion_percent}%` : "Read"}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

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
              {(!activity || activity.length === 0) && <p className="text-xs text-zinc-500 py-4 text-center">No activity recorded yet.</p>}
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
                    <div className="text-[11px] text-zinc-500 uppercase">
                      {p.provider_type} · {formatDate(p.last_sync_at)}
                    </div>
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] ${
                      p.is_disconnected
                        ? "bg-zinc-800 text-zinc-400"
                        : p.last_sync_status === "failed"
                        ? "bg-rose-500/15 text-rose-400"
                        : p.is_paused
                        ? "bg-amber-500/15 text-amber-300"
                        : "bg-emerald-500/15 text-emerald-400"
                    }`}
                  >
                    {p.is_disconnected ? "Disconnected" : p.is_paused ? "Paused" : p.last_sync_status || "Configured"}
                  </span>
                </div>
              ))}
              {dash.providers.length === 0 && (
                <div className="rounded-xl border border-dashed border-zinc-800 p-4 text-center text-xs text-zinc-400">
                  No external providers connected yet.{" "}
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
