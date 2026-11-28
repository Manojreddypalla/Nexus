import React, { Component, ErrorInfo, ReactNode, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { apiFetch } from "../lib/api";
import { formatDate, formatDurationFull, formatHours } from "../lib/format";

class WidgetErrorBoundary extends Component<{ title: string; children: ReactNode }, { hasError: boolean; message: string }> {
  constructor(props: { title: string; children: ReactNode }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }
  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error?.message || "Unexpected rendering error" };
  }
  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(`Statistics widget error (${this.props.title}):`, error, info);
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-5 text-xs text-rose-200 space-y-2">
          <div className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4 text-rose-400" />
            <span>{this.props.title} failed to render</span>
          </div>
          <p className="text-rose-300/80">{this.state.message}</p>
          <button onClick={() => this.setState({ hasError: false, message: "" })}>Retry widget</button>
        </div>
      );
    }
    return this.props.children;
  }
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function buildCalendarGrid(year: number, heatmapMap: Map<string, { count: number; seconds: number }>) {
  const jan1 = new Date(Date.UTC(year, 0, 1));
  const dec31 = new Date(Date.UTC(year, 11, 31));
  const start = new Date(jan1);
  start.setUTCDate(start.getUTCDate() - jan1.getUTCDay());

  const weeks: Array<{ date: string; inYear: boolean; count: number; seconds: number; month: number }[]> = [];
  const monthLabels: Array<{ weekIdx: number; label: string }> = [];
  let lastMonth = -1;

  const cursor = new Date(start);
  let weekIdx = 0;
  while (cursor <= dec31 || cursor.getUTCDay() !== 0) {
    const col: Array<{ date: string; inYear: boolean; count: number; seconds: number; month: number }> = [];
    for (let d = 0; d < 7; d++) {
      const iso = cursor.toISOString().slice(0, 10);
      const inYear = cursor.getUTCFullYear() === year;
      const m = cursor.getUTCMonth();
      if (inYear && d === 0 && m !== lastMonth) {
        monthLabels.push({ weekIdx, label: MONTHS[m] });
        lastMonth = m;
      }
      const stat = heatmapMap.get(iso) || { count: 0, seconds: 0 };
      col.push({ date: iso, inYear, count: stat.count, seconds: stat.seconds, month: m });
      cursor.setUTCDate(cursor.getUTCDate() + 1);
    }
    weeks.push(col);
    weekIdx += 1;
    if (cursor > dec31 && cursor.getUTCDay() === 0) break;
  }

  return { weeks, monthLabels };
}

function getHeatColor(value: number, metric: "events" | "duration"): string {
  if (value <= 0) return "bg-zinc-900 border-zinc-800/70";
  if (metric === "events") {
    if (value >= 5) return "bg-indigo-400 border-indigo-300/60";
    if (value >= 3) return "bg-indigo-500 border-indigo-400/50";
    if (value >= 2) return "bg-indigo-700 border-indigo-600/50";
    return "bg-indigo-950 border-indigo-800/70";
  }
  const mins = value / 60;
  if (mins >= 120) return "bg-emerald-400 border-emerald-300/60";
  if (mins >= 60) return "bg-emerald-500 border-emerald-400/50";
  if (mins >= 15) return "bg-emerald-700 border-emerald-600/50";
  return "bg-emerald-950 border-emerald-800/70";
}

const AnalyticsInner: React.FC<{ mode?: "statistics" | "calendar" | "recap" }> = ({ mode = "statistics" }) => {
  const navigate = useNavigate();
  const currentYear = new Date().getUTCFullYear();
  const [tab, setTab] = useState<"overview" | "gaming" | "watching" | "reading">("overview");
  const [selectedYear, setSelectedYear] = useState<number>(currentYear);
  const [rangePreset, setRangePreset] = useState<string>("this_year");
  const [customStart, setCustomStart] = useState<string>("");
  const [customEnd, setCustomEnd] = useState<string>("");
  const [mediaCategory, setMediaCategory] = useState<string>("");
  const [metric, setMetric] = useState<"events" | "duration">("events");
  const [selectedDay, setSelectedDay] = useState<{ date: string; count: number; seconds: number } | null>(null);

  const params = new URLSearchParams();
  params.set("year", String(selectedYear));
  params.set("range_preset", rangePreset);
  if (rangePreset === "custom" && customStart && customEnd) {
    params.set("start_date", customStart);
    params.set("end_date", customEnd);
  }
  if (mediaCategory) params.set("media_category", mediaCategory);

  const {
    data: overview,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["analytics-overview", selectedYear, rangePreset, customStart, customEnd, mediaCategory],
    queryFn: () => apiFetch<any>(`/analytics/overview?${params.toString()}`),
  });

  const { data: recentActivity } = useQuery({
    queryKey: ["analytics-recent-activity"],
    queryFn: () => apiFetch<any[]>("/activity?limit=8"),
  });

  const heatmapMap = useMemo(() => {
    const map = new Map<string, { count: number; seconds: number }>();
    const list = Array.isArray(overview?.heatmap) ? overview.heatmap : [];
    for (const d of list) {
      map.set(d.date, { count: d.count || 0, seconds: d.seconds || 0 });
    }
    return map;
  }, [overview?.heatmap]);

  const { weeks, monthLabels } = useMemo(
    () => buildCalendarGrid(selectedYear, heatmapMap),
    [selectedYear, heatmapMap]
  );

  if (isError) {
    return (
      <div className="max-w-3xl mx-auto rounded-2xl border border-rose-500/30 bg-rose-500/10 p-8 text-center space-y-3">
        <AlertTriangle className="mx-auto h-8 w-8 text-rose-400" />
        <h2 className="text-base font-semibold text-white">Statistics could not be loaded</h2>
        <p className="text-xs text-rose-200">{(error as Error)?.message || "Unable to reach analytics service."}</p>
        <button
          type="button"
          onClick={() => refetch()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-4 py-2 text-xs font-medium text-white hover:bg-rose-500"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Retry
        </button>
      </div>
    );
  }

  if (isLoading || !overview) {
    return <div className="h-96 animate-pulse rounded-2xl bg-zinc-900 border border-zinc-800 max-w-6xl mx-auto" />;
  }

  const years = [currentYear, currentYear - 1, currentYear - 2];
  const gSum = overview.gaming_summary || {};
  const wSum = overview.watching_summary || {};
  const rSum = overview.reading_summary || {};
  const gStats = overview.gaming_session_stats || {};
  const monthlyData = Array.isArray(overview.monthly) ? overview.monthly : [];
  const yearlyData = Array.isArray(overview.yearly) ? overview.yearly : [];
  const statusDist = Array.isArray(overview.game_status_distribution) ? overview.game_status_distribution : [];
  const playtimeBySource = Array.isArray(overview.playtime_by_source) ? overview.playtime_by_source : [];
  const libGenres = Array.isArray(overview.library_genre_distribution) ? overview.library_genre_distribution : [];
  const playedGenres = Array.isArray(overview.most_played_genres) ? overview.most_played_genres : [];
  const watchGenres = Array.isArray(overview.most_watched_genres) ? overview.most_watched_genres : [];
  const readGenres = Array.isArray(overview.reading_genre_distribution) ? overview.reading_genre_distribution : [];
  const favAuthors = Array.isArray(overview.favorite_authors) ? overview.favorite_authors : [];

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">
            {mode === "calendar"
              ? "Entertainment Calendar & Heatmap"
              : mode === "recap"
              ? `Yearly Entertainment Recap (${selectedYear})`
              : "Statistics & Analytics"}
          </h1>
          <p className="text-xs text-zinc-400 mt-1">{overview.provenance_note} Date filters apply to recorded activity and gaming sessions; library and lifetime totals cover all time.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            value={rangePreset}
            onChange={(e) => setRangePreset(e.target.value)}
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-zinc-200"
          >
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
            <option value="this_month">This month</option>
            <option value="this_year">This year</option>
            <option value="all_time">All time</option>
            <option value="custom">Custom range</option>
          </select>
          {rangePreset === "custom" && (
            <>
              <input
                type="date"
                value={customStart}
                onChange={(e) => setCustomStart(e.target.value)}
                className="rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-zinc-200"
              />
              <input
                type="date"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
                className="rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-zinc-200"
              />
            </>
          )}
          <select
            value={selectedYear}
            onChange={(e) => setSelectedYear(Number(e.target.value))}
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-zinc-200"
          >
            {years.map((y) => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
          <select
            value={mediaCategory}
            onChange={(e) => setMediaCategory(e.target.value)}
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-zinc-200"
          >
            <option value="">All Media</option>
            <option value="gaming">Gaming</option>
            <option value="watching">Watching</option>
            <option value="reading">Reading</option>
          </select>
        </div>
      </div>

      {/* Category Tabs */}
      {mode === "statistics" && (
        <div className="flex flex-wrap gap-2 border-b border-zinc-800 pb-3 text-xs">
          {(["overview", "gaming", "watching", "reading"] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`rounded-lg px-3.5 py-1.5 font-medium capitalize transition ${
                tab === t ? "bg-indigo-600 text-white" : "bg-zinc-900 text-zinc-400 hover:text-white"
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      )}

      {/* OVERVIEW TAB */}
      {(tab === "overview" || mode !== "statistics") && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">PC Gaming</div>
              <div className="mt-1.5 text-2xl font-bold text-indigo-400">{formatDurationFull(gSum.total_playtime_seconds)}</div>
              <div className="mt-1 text-[11px] text-zinc-500">{gSum.total_games ?? 0} games · {gSum.completed ?? 0} completed</div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Watching</div>
              <div className="mt-1.5 text-2xl font-bold text-emerald-400">
                {wSum.movies_watched ?? 0}/{wSum.total_movies ?? 0} Movies
              </div>
              <div className="mt-1 text-[11px] text-zinc-500">{wSum.episodes_watched ?? 0} episodes watched</div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Reading</div>
              <div className="mt-1.5 text-2xl font-bold text-amber-400">{rSum.books_completed ?? 0} Books</div>
              <div className="mt-1 text-[11px] text-zinc-500">{rSum.total_series ?? 0} series · {rSum.total_books ?? 0} total vols</div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Rating &amp; Favorites</div>
              <div className="mt-1.5 text-2xl font-bold text-white">{overview.average_rating ?? "—"} / 10</div>
              <div className="mt-1 text-[11px] text-zinc-500">{overview.favorites_count ?? 0} favorites · {overview.total_items ?? 0} items</div>
            </div>
          </div>

          <WidgetErrorBoundary title="Activity Calendar Heatmap">
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-white">Activity Calendar ({selectedYear})</h2>
                  <p className="text-[11px] text-zinc-500">Full calendar-year dated activity grid · Click any square for daily totals</p>
                </div>
                <div className="flex rounded-lg border border-zinc-800 bg-zinc-900 p-0.5 text-xs">
                  <button
                    type="button"
                    onClick={() => setMetric("events")}
                    className={`rounded px-2.5 py-1 ${metric === "events" ? "bg-indigo-600 text-white" : "text-zinc-400"}`}
                  >
                    Events
                  </button>
                  <button
                    type="button"
                    onClick={() => setMetric("duration")}
                    className={`rounded px-2.5 py-1 ${metric === "duration" ? "bg-emerald-600 text-white" : "text-zinc-400"}`}
                  >
                    Duration
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto pb-2">
                <div className="inline-block min-w-[700px]">
                  <div className="mb-1 flex pl-8 text-[10px] text-zinc-500 relative h-4">
                    {monthLabels.map((m) => (
                      <span key={`${m.label}-${m.weekIdx}`} style={{ position: "absolute", left: `${32 + m.weekIdx * 14}px` }}>
                        {m.label}
                      </span>
                    ))}
                  </div>
                  <div className="flex gap-1">
                    <div className="flex flex-col justify-between pr-1.5 text-[10px] text-zinc-500 py-0.5 w-7">
                      {WEEKDAYS.map((w, idx) => (
                        <span key={w} className="h-3 leading-3">{idx % 2 === 1 ? w : ""}</span>
                      ))}
                    </div>
                    <div className="flex gap-[3px]">
                      {weeks.map((week, wIdx) => (
                        <div key={wIdx} className="flex flex-col gap-[3px]">
                          {week.map((day) => {
                            const val = metric === "events" ? day.count : day.seconds;
                            const isSelected = selectedDay?.date === day.date;
                            return (
                              <button
                                key={day.date}
                                type="button"
                                disabled={!day.inYear}
                                onClick={() => day.inYear && setSelectedDay(day)}
                                title={day.inYear ? `${day.date}: ${day.count} events · ${formatDurationFull(day.seconds)}` : ""}
                                className={`h-[11px] w-[11px] rounded-[2px] border transition ${
                                  !day.inYear
                                    ? "border-transparent bg-transparent cursor-default"
                                    : `${day.count === 0 && (day.date < overview.tracking_started_at || day.date > new Date().toISOString().slice(0, 10)) ? "bg-transparent border-dashed border-zinc-800" : getHeatColor(val, metric)} ${isSelected ? "ring-2 ring-white" : "hover:ring-1 hover:ring-zinc-400"}`
                                }`}
                              />
                            );
                          })}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-zinc-400 pt-1 border-t border-zinc-800/70">
                <div>
                  {selectedDay ? (
                    <span>
                      <strong className="text-white">{selectedDay.date}</strong>: {selectedDay.count} recorded events ·{" "}
                      {formatDurationFull(selectedDay.seconds)}
                    </span>
                  ) : (
                    <span>Select a day square to inspect recorded events and duration.</span>
                  )}
                </div>
                <div className="flex items-center gap-1.5">
                  <span>Less</span>
                  <span className="h-2.5 w-2.5 rounded-[2px] border border-zinc-800 bg-zinc-900" />
                  <span className={`h-2.5 w-2.5 rounded-[2px] ${metric === "events" ? "bg-indigo-950" : "bg-emerald-950"}`} />
                  <span className={`h-2.5 w-2.5 rounded-[2px] ${metric === "events" ? "bg-indigo-700" : "bg-emerald-700"}`} />
                  <span className={`h-2.5 w-2.5 rounded-[2px] ${metric === "events" ? "bg-indigo-500" : "bg-emerald-500"}`} />
                  <span className={`h-2.5 w-2.5 rounded-[2px] ${metric === "events" ? "bg-indigo-400" : "bg-emerald-400"}`} />
                  <span>More</span>
                </div>
              </div>
            </div>
          </WidgetErrorBoundary>

          <WidgetErrorBoundary title="Monthly Activity Chart">
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5">
              <h2 className="mb-4 text-sm font-semibold text-white">Monthly Recorded Activity (Hours)</h2>
              {monthlyData.length > 0 ? (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={monthlyData}>
                      <XAxis dataKey="month" stroke="#71717a" fontSize={12} />
                      <YAxis stroke="#71717a" fontSize={12} />
                      <Tooltip contentStyle={{ backgroundColor: "#18181f", borderColor: "#27272a", borderRadius: 8 }} />
                      <Legend />
                      <Bar dataKey="gaming_hours" name="Gaming (h)" fill="#6366f1" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="watching_hours" name="Watching (h)" fill="#10b981" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="reading_hours" name="Reading (h)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="flex h-48 items-center justify-center rounded-xl border border-dashed border-zinc-800 text-xs text-zinc-500">
                  No dated activity events recorded in this date range.
                </div>
              )}
            </div>
          </WidgetErrorBoundary>

          <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-2.5">
            <h2 className="text-sm font-semibold text-white">Recent Entertainment Activity</h2>
            {(recentActivity || []).slice(0, 6).map((ev: any) => (
              <div key={ev.id} className="flex items-center justify-between rounded-lg bg-zinc-900/50 px-3 py-2 text-xs">
                <span className="text-zinc-200 truncate">{ev.title}</span>
                <span className="text-zinc-500 shrink-0 ml-3">{formatDate(ev.occurred_at)}</span>
              </div>
            ))}
            {(!recentActivity || recentActivity.length === 0) && (
              <p className="text-xs text-zinc-500">No recent activity recorded yet.</p>
            )}
          </div>
        </div>
      )}

      {/* GAMING TAB */}
      {mode === "statistics" && tab === "gaming" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Effective Lifetime</div>
              <div className="mt-1.5 text-2xl font-bold text-indigo-400">{formatDurationFull(gSum.total_playtime_seconds)}</div>
              <div className="mt-1 text-[11px] text-zinc-500">Steam: {formatHours(gSum.steam_playtime_seconds)} · Manual: {formatHours(gSum.manual_sessions_seconds)}</div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Recorded Sessions</div>
              <div className="mt-1.5 text-2xl font-bold text-white">{gStats.total_recorded_sessions ?? 0}</div>
              <div className="mt-1 text-[11px] text-zinc-500">
                {gStats.total_recorded_sessions > 0
                  ? `Avg: ${formatDurationFull(gStats.average_session_seconds)} · Max: ${formatDurationFull(gStats.longest_session_seconds)}`
                  : "No recorded gaming sessions yet."}
              </div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Completed / Unplayed</div>
              <div className="mt-1.5 text-2xl font-bold text-white">{gSum.completed ?? 0} / {gSum.unplayed ?? 0}</div>
              <div className="mt-1 text-[11px] text-zinc-500">Backlog: {gSum.backlog ?? 0} · Previously played: {gSum.previously_played ?? 0}</div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Active Playthroughs</div>
              <div className="mt-1.5 text-2xl font-bold text-emerald-400">{gSum.currently_playing ?? 0}</div>
              <div className="mt-1 text-[11px] text-zinc-500">Explicitly marked Playing</div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Most Played Games</h2>
              {(gSum.most_played || []).map((g: any) => (
                <div
                  key={g.id}
                  onClick={() => navigate(`/item/${g.id}`)}
                  className="flex cursor-pointer items-center justify-between rounded-lg bg-zinc-900/50 px-3 py-2 text-xs hover:bg-zinc-900"
                >
                  <span className="text-zinc-200 truncate">{g.title}</span>
                  <span className="text-indigo-400 font-semibold shrink-0 ml-2">{formatDurationFull(g.effective_playtime_seconds)}</span>
                </div>
              ))}
              {(!gSum.most_played || gSum.most_played.length === 0) && (
                <p className="text-xs text-zinc-500">No game playtime recorded yet.</p>
              )}
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Most Played Genres (By Playtime)</h2>
              {playedGenres.map((g: any) => (
                <div key={g.genre} className="flex items-center justify-between text-xs">
                  <span className="text-zinc-300">{g.genre}</span>
                  <span className="rounded bg-indigo-500/20 px-2 py-0.5 font-medium text-indigo-300">{formatHours(g.seconds)}</span>
                </div>
              ))}
              {playedGenres.length === 0 && <p className="text-xs text-zinc-500">No genre playtime metadata available.</p>}
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Playtime by Source</h2>
              {playtimeBySource.map((s: any) => (
                <div key={s.source} className="flex items-center justify-between text-xs">
                  <span className="capitalize text-zinc-300">{s.source}</span>
                  <span className="rounded bg-zinc-800 px-2 py-0.5 font-medium text-zinc-200">{formatDurationFull(s.seconds)}</span>
                </div>
              ))}
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Game Status Distribution</h2>
              {statusDist.map((st: any) => (
                <div key={st.status} className="flex items-center justify-between text-xs">
                  <span className="capitalize text-zinc-300">{String(st.status).replace(/_/g, " ")}</span>
                  <span className="rounded bg-zinc-800 px-2 py-0.5 font-medium text-zinc-200">{st.count}</span>
                </div>
              ))}
            </div>
          </div>

          <WidgetErrorBoundary title="Yearly Gaming Activity">
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5">
              <h2 className="mb-3 text-sm font-semibold text-white">Yearly Recorded Gaming Hours</h2>
              {yearlyData.length > 0 ? (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={yearlyData}>
                      <XAxis dataKey="year" stroke="#71717a" fontSize={12} />
                      <YAxis stroke="#71717a" fontSize={12} />
                      <Tooltip contentStyle={{ backgroundColor: "#18181f", borderColor: "#27272a", borderRadius: 8 }} />
                      <Bar dataKey="gaming_hours" name="Gaming (h)" fill="#6366f1" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-xs text-zinc-500">Historical Steam session data is unavailable without dated timestamps.</p>
              )}
            </div>
          </WidgetErrorBoundary>
        </div>
      )}

      {/* WATCHING TAB */}
      {mode === "statistics" && tab === "watching" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Movies (Watched / Total)</div>
              <div className="mt-1.5 text-2xl font-bold text-emerald-400">{wSum.movies_watched ?? 0} / {wSum.total_movies ?? 0}</div>
              <div className="mt-1 text-[11px] text-zinc-500">Unwatched: {wSum.movies_unwatched ?? 0}</div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">TV &amp; Anime Series</div>
              <div className="mt-1.5 text-2xl font-bold text-white">{wSum.total_shows ?? 0}</div>
              <div className="mt-1 text-[11px] text-zinc-500">{wSum.series_completed ?? 0} completed · {wSum.episodes_watched ?? 0} episodes watched</div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Continue Watching</div>
              <div className="mt-1.5 text-2xl font-bold text-indigo-400">{wSum.continue_watching_count ?? 0}</div>
              <div className="mt-1 text-[11px] text-zinc-500">Active Jellyfin resume queue</div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Watch Duration</div>
              <div className="mt-1.5 text-xl font-bold text-white">
                {wSum.recorded_watch_seconds != null ? formatDurationFull(wSum.recorded_watch_seconds) : "Not recorded"}
              </div>
              <div className="mt-1 text-[11px] text-zinc-500">
                {wSum.estimated_watch_seconds != null
                  ? `Estimated runtime: ${formatDurationFull(wSum.estimated_watch_seconds)}`
                  : "Viewing duration has not been recorded."}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Most Watched Genres</h2>
              {watchGenres.map((g: any) => (
                <div key={g.genre} className="flex items-center justify-between text-xs">
                  <span className="text-zinc-300">{g.genre}</span>
                  <span className="rounded bg-emerald-500/20 px-2 py-0.5 font-medium text-emerald-300">{g.count}</span>
                </div>
              ))}
              {watchGenres.length === 0 && <p className="text-xs text-zinc-500">Connect Jellyfin to view watching genres.</p>}
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Library Genre Distribution (All Media)</h2>
              {libGenres.map((g: any) => (
                <div key={g.genre} className="flex items-center justify-between text-xs">
                  <span className="text-zinc-300">{g.genre}</span>
                  <span className="rounded bg-zinc-800 px-2 py-0.5 font-medium text-zinc-200">{g.count}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* READING TAB */}
      {mode === "statistics" && tab === "reading" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Reading Series</div>
              <div className="mt-1.5 text-2xl font-bold text-amber-400">{rSum.total_series ?? 0}</div>
              <div className="mt-1 text-[11px] text-zinc-500">
                {rSum.currently_reading ?? 0} reading · {rSum.completed_series ?? 0} completed
              </div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Books Completed / Total</div>
              <div className="mt-1.5 text-2xl font-bold text-white">{rSum.books_completed ?? 0} / {rSum.total_books ?? 0}</div>
              <div className="mt-1 text-[11px] text-zinc-500">
                Unread: {rSum.unread_books ?? 0} · Completion: {rSum.completion_percent ?? 0}%
              </div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Pages Read (Recorded)</div>
              <div className="mt-1.5 text-2xl font-bold text-emerald-400">
                {rSum.pages_read != null ? rSum.pages_read.toLocaleString() : "Not tracked"}
              </div>
              <div className="mt-1 text-[11px] text-zinc-500">
                {rSum.recorded_reading_seconds != null ? formatDurationFull(rSum.recorded_reading_seconds) : "Komga does not expose reading time"}
              </div>
            </div>
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-4">
              <div className="text-xs text-zinc-400">Manga vs Comics</div>
              <div className="mt-1.5 text-2xl font-bold text-white">{rSum.total_manga ?? 0} / {rSum.total_comics ?? 0}</div>
              <div className="mt-1 text-[11px] text-zinc-500">Synced from Komga libraries</div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Recently Read Series</h2>
              {(rSum.recently_read || []).map((r: any) => (
                <div
                  key={r.id}
                  onClick={() => navigate(`/item/${r.id}`)}
                  className="flex cursor-pointer items-center justify-between text-xs hover:text-amber-300"
                >
                  <span className="truncate text-zinc-200">{r.title}</span>
                  <span className="text-zinc-500 shrink-0 ml-2">{formatDate(r.last_read_at)}</span>
                </div>
              ))}
              {(!rSum.recently_read || rSum.recently_read.length === 0) && (
                <p className="text-xs text-zinc-500">No recent Komga reading timestamps yet.</p>
              )}
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Favorite Authors</h2>
              {favAuthors.map((a: any) => (
                <div key={a.author} className="flex items-center justify-between text-xs">
                  <span className="text-zinc-300 truncate">{a.author}</span>
                  <span className="rounded bg-zinc-800 px-2 py-0.5 font-medium text-zinc-200">{a.count}</span>
                </div>
              ))}
              {favAuthors.length === 0 && <p className="text-xs text-zinc-500">No author metadata available yet.</p>}
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Reading Genres</h2>
              {readGenres.map((g: any) => (
                <div key={g.genre} className="flex items-center justify-between text-xs">
                  <span className="text-zinc-300">{g.genre}</span>
                  <span className="rounded bg-amber-500/20 px-2 py-0.5 font-medium text-amber-300">{g.count}</span>
                </div>
              ))}
              {readGenres.length === 0 && <p className="text-xs text-zinc-500">Connect Komga to view reading genres.</p>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export const AnalyticsPage: React.FC<{ mode?: "statistics" | "calendar" | "recap" }> = (props) => (
  <WidgetErrorBoundary title="Statistics Page">
    <AnalyticsInner {...props} />
  </WidgetErrorBoundary>
);
