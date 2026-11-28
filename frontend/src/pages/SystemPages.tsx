import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Sparkles, Trash2 } from "lucide-react";
import { apiFetch, getToken } from "../lib/api";

export const ImportExportPage: React.FC = () => {
  const [msg, setMsg] = useState<string | null>(null);

  const downloadFile = async (format: "json" | "csv") => {
    const res = await fetch(`/api/v1/system/export/${format}`, {
      headers: { Authorization: `Bearer ${getToken()}` },
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `nexus-export.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportJson = async (file: File) => {
    const text = await file.text();
    const parsed = JSON.parse(text);
    const res = await apiFetch<any>("/system/import/json", {
      method: "POST",
      body: JSON.stringify({ items: parsed.items || [] }),
    });
    setMsg(`Imported ${res.imported} new items.`);
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Import & Export</h1>
        <p className="text-xs text-zinc-400">Full data ownership. Exports strictly exclude authentication tokens and provider API keys.</p>
      </div>

      {msg && <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-300">{msg}</div>}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Export Library</h2>
          <div className="flex gap-2">
            <button onClick={() => downloadFile("json")} className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white">
              <Download className="h-3.5 w-3.5" /> Export JSON
            </button>
            <button onClick={() => downloadFile("csv")} className="flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3.5 py-2 text-xs font-medium text-zinc-200">
              <Download className="h-3.5 w-3.5" /> Export CSV
            </button>
          </div>
        </div>

        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Import JSON Backup</h2>
          <input
            type="file"
            accept=".json"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleImportJson(f);
            }}
            className="text-xs text-zinc-400"
          />
        </div>
      </div>
    </div>
  );
};

export const SettingsPage: React.FC<{ onPrefsUpdated?: () => void }> = ({ onPrefsUpdated }) => {
  const qc = useQueryClient();
  const { data: prefs } = useQuery({
    queryKey: ["preferences"],
    queryFn: () => apiFetch<any>("/system/preferences"),
  });
  const { data: me } = useQuery({
    queryKey: ["auth-me"],
    queryFn: () => apiFetch<any>("/auth/me"),
  });

  const [appName, setAppName] = useState("");
  const [accent, setAccent] = useState("#6366f1");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [pwMsg, setPwMsg] = useState<string | null>(null);

  const savePrefs = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/system/preferences", {
      method: "PATCH",
      body: JSON.stringify({
        app_name: appName || prefs?.app_name || "Nexus",
        accent_color: accent,
      }),
    });
    document.documentElement.style.setProperty("--nexus-accent", accent);
    qc.invalidateQueries({ queryKey: ["preferences"] });
    onPrefsUpdated?.();
  };

  const seedDemo = async () => {
    await apiFetch("/system/demo/seed", { method: "POST" });
    qc.invalidateQueries();
  };

  const clearDemo = async () => {
    await apiFetch("/system/demo/clear", { method: "POST" });
    qc.invalidateQueries();
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMsg(null);
    try {
      await apiFetch("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setPwMsg("Password updated successfully.");
    } catch (err: any) {
      setPwMsg(err.message || "Failed to update password");
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Settings & Personalization</h1>
        <p className="text-xs text-zinc-400">Customize Nexus branding, accent colors, and Demo Mode data.</p>
      </div>

      <form onSubmit={savePrefs} className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
        <div>
          <label className="mb-1 block text-xs text-zinc-400">Application Name</label>
          <input value={appName} onChange={(e) => setAppName(e.target.value)} placeholder={prefs?.app_name || "Nexus"} className="w-full max-w-sm rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
        </div>
        <div>
          <label className="mb-1 block text-xs text-zinc-400">Accent Color</label>
          <input type="color" value={accent} onChange={(e) => setAccent(e.target.value)} className="h-9 w-16 rounded border border-zinc-800 bg-zinc-900" />
        </div>
        <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white">
          Save Preferences
        </button>
      </form>

      <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-white">Account & Security</h2>
          <p className="text-xs text-zinc-400">Signed in as <strong className="text-zinc-200">{me?.username || "—"}</strong> ({me?.display_name || "—"})</p>
        </div>
        {pwMsg && <div className="rounded-lg border border-indigo-500/30 bg-indigo-500/10 px-3 py-2 text-xs text-indigo-200">{pwMsg}</div>}
        <form onSubmit={handleChangePassword} className="flex flex-wrap items-end gap-3">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Current Password</label>
            <input type="password" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">New Password</label>
            <input type="password" required minLength={6} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
          </div>
          <button type="submit" className="rounded-lg bg-zinc-800 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-700">
            Update Password
          </button>
        </form>
      </div>

      <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
        <h2 className="text-sm font-semibold text-white">Demo Mode Data</h2>
        <p className="text-xs text-zinc-400">Populate or remove sample games, movies, TV shows, anime, manga, and comics.</p>
        <div className="flex gap-3">
          <button onClick={seedDemo} className="flex items-center gap-1.5 rounded-lg bg-zinc-800 px-3.5 py-2 text-xs font-medium text-white hover:bg-zinc-700">
            <Sparkles className="h-3.5 w-3.5 text-indigo-400" /> Seed Demo Data
          </button>
          <button onClick={clearDemo} className="flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2 text-xs font-medium text-rose-300 hover:bg-rose-500/20">
            <Trash2 className="h-3.5 w-3.5" /> Clear Demo Data
          </button>
        </div>
      </div>
    </div>
  );
};
