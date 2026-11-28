import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Plus, Calendar as CalendarIcon } from "lucide-react";
import { apiFetch } from "../lib/api";
import { formatDurationFull } from "../lib/format";

export const CalendarPage: React.FC = () => {
  const qc = useQueryClient();
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [category, setCategory] = useState("");
  const [selectedDay, setSelectedDay] = useState<string>(now.toISOString().slice(0, 10));

  const [showAdd, setShowAdd] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newHours, setNewHours] = useState("");

  const { data } = useQuery({
    queryKey: ["calendar", year, month, category],
    queryFn: () =>
      apiFetch<{ year: number; month: number; days: Record<string, any[]> }>(
        `/calendar?year=${year}&month=${month}${category ? `&media_category=${category}` : ""}`
      ),
  });

  const firstDayOfMonth = new Date(year, month - 1, 1).getDay();
  const daysInMonth = new Date(year, month, 0).getDate();
  const monthLabel = new Date(year, month - 1, 1).toLocaleDateString(undefined, { month: "long", year: "numeric" });

  const prevMonth = () => {
    if (month === 1) {
      setYear((y) => y - 1);
      setMonth(12);
    } else {
      setMonth((m) => m - 1);
    }
  };

  const nextMonth = () => {
    if (month === 12) {
      setYear((y) => y + 1);
      setMonth(1);
    } else {
      setMonth((m) => m + 1);
    }
  };

  const goToday = () => {
    const t = new Date();
    setYear(t.getFullYear());
    setMonth(t.getMonth() + 1);
    setSelectedDay(t.toISOString().slice(0, 10));
  };

  const handleAddOnDate = async (e: React.FormEvent) => {
    e.preventDefault();
    const secs = Math.round((parseFloat(newHours) || 0) * 3600);
    await apiFetch("/activity", {
      method: "POST",
      body: JSON.stringify({
        title: newTitle,
        occurred_at: `${selectedDay}T18:00:00Z`,
        duration_seconds: secs > 0 ? secs : null,
      }),
    });
    setNewTitle("");
    setNewHours("");
    setShowAdd(false);
    qc.invalidateQueries({ queryKey: ["calendar"] });
    qc.invalidateQueries({ queryKey: ["activity-timeline"] });
  };

  const selectedEvents = data?.days?.[selectedDay] || [];

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Entertainment Calendar</h1>
          <p className="text-xs text-zinc-400">Displays only recorded activities with known dates.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-200"
          >
            <option value="">All Categories</option>
            <option value="gaming">Gaming</option>
            <option value="watching">Watching</option>
            <option value="reading">Reading</option>
          </select>
          <button onClick={goToday} className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-200 hover:bg-zinc-800">
            Today
          </button>
          <div className="flex items-center rounded-lg border border-zinc-800 bg-zinc-900">
            <button onClick={prevMonth} className="p-1.5 text-zinc-400 hover:text-white"><ChevronLeft className="h-4 w-4" /></button>
            <span className="px-3 text-xs font-medium text-white min-w-[130px] text-center">{monthLabel}</span>
            <button onClick={nextMonth} className="p-1.5 text-zinc-400 hover:text-white"><ChevronRight className="h-4 w-4" /></button>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-2xl border border-zinc-800 bg-[#111115] p-4">
          <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-semibold text-zinc-500 mb-2">
            {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => (
              <div key={d} className="py-1">{d}</div>
            ))}
          </div>
          <div className="grid grid-cols-7 gap-1.5">
            {Array.from({ length: firstDayOfMonth }).map((_, idx) => (
              <div key={`empty-${idx}`} className="h-20 rounded-lg bg-zinc-950/40" />
            ))}
            {Array.from({ length: daysInMonth }).map((_, idx) => {
              const dayNum = idx + 1;
              const iso = `${year}-${String(month).padStart(2, "0")}-${String(dayNum).padStart(2, "0")}`;
              const evs = data?.days?.[iso] || [];
              const isSelected = selectedDay === iso;
              return (
                <button
                  key={iso}
                  onClick={() => setSelectedDay(iso)}
                  className={`h-20 rounded-xl border p-2 text-left flex flex-col justify-between transition ${
                    isSelected
                      ? "border-indigo-500 bg-indigo-500/15"
                      : "border-zinc-800/70 bg-zinc-900/40 hover:border-zinc-700"
                  }`}
                >
                  <span className="text-xs font-medium text-zinc-300">{dayNum}</span>
                  {evs.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {evs.slice(0, 3).map((e: any) => (
                        <span
                          key={e.id}
                          className={`h-1.5 w-1.5 rounded-full ${
                            e.category === "gaming" ? "bg-indigo-400" : e.category === "watching" ? "bg-emerald-400" : "bg-amber-400"
                          }`}
                        />
                      ))}
                      {evs.length > 3 && <span className="text-[10px] text-zinc-400">+{evs.length - 3}</span>}
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        </div>

        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <CalendarIcon className="h-4 w-4 text-indigo-400" />
              {selectedDay}
            </div>
            <button
              onClick={() => setShowAdd(true)}
              className="flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-500"
            >
              <Plus className="h-3 w-3" /> Add
            </button>
          </div>

          <div className="space-y-2.5">
            {selectedEvents.map((ev: any) => (
              <div key={ev.id} className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-3 text-xs space-y-1">
                <div className="font-medium text-white">{ev.title}</div>
                <div className="text-[11px] text-zinc-500">
                  {ev.source_provider} · {ev.provenance}
                  {ev.duration_seconds ? ` · ${formatDurationFull(ev.duration_seconds)}` : ""}
                </div>
              </div>
            ))}
            {selectedEvents.length === 0 && (
              <p className="text-xs text-zinc-500 py-6 text-center">No recorded activity on {selectedDay}.</p>
            )}
          </div>
        </div>
      </div>

      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
          <form onSubmit={handleAddOnDate} className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <h2 className="text-base font-semibold text-white">Add Historical Activity ({selectedDay})</h2>
            <input required value={newTitle} onChange={(e) => setNewTitle(e.target.value)} placeholder="Activity description (e.g. Played Elden Ring)" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
            <input type="number" step="0.25" min="0" value={newHours} onChange={(e) => setNewHours(e.target.value)} placeholder="Duration in hours (optional)" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowAdd(false)} className="px-4 py-2 text-xs text-zinc-400">Cancel</button>
              <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white">Save</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
