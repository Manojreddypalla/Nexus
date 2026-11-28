import React from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts";
import { apiFetch } from "../lib/api";
import { formatDurationFull } from "../lib/format";

export const AnalyticsPage: React.FC<{ mode?: "statistics" | "calendar" | "recap" }> = ({ mode = "statistics" }) => {
  const { data: overview, isLoading } = useQuery({
    queryKey: ["analytics-overview"],
    queryFn: () => apiFetch<any>("/analytics/overview"),
  });

  const { data: dash } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => apiFetch<any>("/analytics/dashboard"),
  });

  if (isLoading || !overview) {
    return <div className="h-96 animate-pulse rounded-2xl bg-zinc-900 border border-zinc-800 max-w-6xl mx-auto" />;
  }

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">
          {mode === "calendar" ? "Entertainment Calendar & Heatmap" : mode === "recap" ? "Yearly Entertainment Recap" : "Analytics & Statistics"}
        </h1>
        <p className="text-xs text-zinc-400 mt-1">{overview.provenance_note}</p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5">
          <div className="text-xs text-zinc-400">Recorded Gaming Sessions</div>
          <div className="mt-2 text-2xl font-bold text-white">{overview.gaming_session_stats.total_recorded_sessions}</div>
          <div className="mt-1 text-xs text-zinc-500">
            Avg: {formatDurationFull(overview.gaming_session_stats.average_session_seconds)} · Longest: {formatDurationFull(overview.gaming_session_stats.longest_session_seconds)}
          </div>
        </div>
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5">
          <div className="text-xs text-zinc-400">Average Personal Rating</div>
          <div className="mt-2 text-2xl font-bold text-amber-400">{overview.average_rating ?? "—"} / 10</div>
          <div className="mt-1 text-xs text-zinc-500">Across all rated items</div>
        </div>
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5">
          <div className="text-xs text-zinc-400">Reading Pages Recorded</div>
          <div className="mt-2 text-2xl font-bold text-emerald-400">{dash?.reading?.pages_read ?? 0}</div>
          <div className="mt-1 text-xs text-zinc-500">{dash?.reading?.books_completed ?? 0} volumes completed</div>
        </div>
      </div>

      <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5">
        <h2 className="mb-4 text-sm font-semibold text-white">Monthly Activity (Hours)</h2>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={overview.monthly}>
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
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5">
          <h2 className="mb-3 text-sm font-semibold text-white">Top Genres</h2>
          <div className="space-y-2">
            {overview.top_genres.map((g: any) => (
              <div key={g.genre} className="flex items-center justify-between text-xs">
                <span className="text-zinc-300">{g.genre}</span>
                <span className="rounded bg-zinc-800 px-2 py-0.5 font-medium text-zinc-200">{g.count}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5">
          <h2 className="mb-3 text-sm font-semibold text-white">Recorded Activity Heatmap Days</h2>
          <div className="flex flex-wrap gap-1.5">
            {overview.heatmap.map((d: any) => (
              <div
                key={d.date}
                title={`${d.date}: ${d.count} events (${formatDurationFull(d.seconds)})`}
                className={`h-4 w-4 rounded-sm ${
                  d.count >= 3 ? "bg-indigo-400" : d.count === 2 ? "bg-indigo-600" : "bg-indigo-900"
                }`}
              />
            ))}
            {overview.heatmap.length === 0 && <p className="text-xs text-zinc-500">No dated activity events yet.</p>}
          </div>
        </div>
      </div>
    </div>
  );
};
