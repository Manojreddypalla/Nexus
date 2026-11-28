import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Server, ExternalLink, RefreshCw, Plus } from "lucide-react";
import { apiFetch } from "../lib/api";

export const ServerManagementPage: React.FC = () => {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");

  const { data: services } = useQuery({
    queryKey: ["services"],
    queryFn: () => apiFetch<any[]>("/system/services"),
  });

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/system/services", { method: "POST", body: JSON.stringify({ name, url, service_type: "custom" }) });
    setName("");
    setUrl("");
    qc.invalidateQueries({ queryKey: ["services"] });
  };

  const handleCheck = async (id: string) => {
    await apiFetch(`/system/services/${id}/check`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["services"] });
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Server Management</h1>
        <p className="text-xs text-zinc-400">Monitor Jellyfin, Komga, Nexus Backend, and custom self-hosted services via API health checks.</p>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {(services || []).map((s) => (
          <div key={s.id} className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Server className="h-4 w-4 text-indigo-400" />
                <div>
                  <div className="font-semibold text-white text-sm">{s.name}</div>
                  <div className="text-[11px] text-zinc-500">{s.url}</div>
                </div>
              </div>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                  s.status === "online" ? "bg-emerald-500/15 text-emerald-400" : s.status === "offline" ? "bg-rose-500/15 text-rose-400" : "bg-zinc-800 text-zinc-400"
                }`}
              >
                {s.status}
              </span>
            </div>
            <div className="flex items-center justify-between text-xs text-zinc-400">
              <span>Latency: {s.response_time_ms !== null ? `${s.response_time_ms} ms` : "—"}</span>
              <div className="flex gap-2">
                {s.id !== "nexus-backend" && (
                  <button onClick={() => handleCheck(s.id)} className="flex items-center gap-1 rounded border border-zinc-700 px-2.5 py-1 text-zinc-200 hover:bg-zinc-800">
                    <RefreshCw className="h-3 w-3" /> Check
                  </button>
                )}
                {s.url.startsWith("http") && (
                  <a href={s.url} target="_blank" rel="noreferrer" className="flex items-center gap-1 rounded bg-zinc-800 px-2.5 py-1 text-zinc-200 hover:bg-zinc-700">
                    <ExternalLink className="h-3 w-3" /> Open
                  </a>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

      <form onSubmit={handleAdd} className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[160px]">
          <label className="mb-1 block text-xs text-zinc-400">Custom Service Name</label>
          <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Sonarr" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
        </div>
        <div className="flex-1 min-w-[220px]">
          <label className="mb-1 block text-xs text-zinc-400">Service URL</label>
          <input required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="http://192.168.1.50:8989" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
        </div>
        <button type="submit" className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500">
          <Plus className="h-3.5 w-3.5" /> Add Shortcut
        </button>
      </form>
    </div>
  );
};
