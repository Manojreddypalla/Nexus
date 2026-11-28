import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Trash2, RefreshCw, AlertTriangle } from "lucide-react";
import { apiFetch, getToken } from "../lib/api";
import { getServerNameSync, getServerUrlSync, isNativeApp, resolveApiUrl, saveServerUrl } from "../lib/serverConfig";

export const ImportExportPage: React.FC = () => {
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [epicText, setEpicText] = useState("");
  const [epicFormat, setEpicFormat] = useState<"legendary" | "json" | "csv">("legendary");
  const [epicPreview, setEpicPreview] = useState<any | null>(null);
  const [dupStrategy, setDupStrategy] = useState<"skip" | "update">("skip");

  const downloadFile = async (format: "json" | "csv") => {
    const res = await fetch(resolveApiUrl(`/system/export/${format}`), {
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
    qc.invalidateQueries({ queryKey: ["library"] });
  };

  const handleEpicPreview = async () => {
    setMsg(null);
    const res = await apiFetch<any>("/system/import/epic/preview", {
      method: "POST",
      body: JSON.stringify({ raw_text: epicText, format: epicFormat }),
    });
    setEpicPreview(res);
  };

  const handleEpicConfirm = async () => {
    if (!epicPreview) return;
    const res = await apiFetch<any>("/system/import/epic/confirm", {
      method: "POST",
      body: JSON.stringify({ games: epicPreview.games, duplicate_strategy: dupStrategy }),
    });
    setMsg(`Epic Import complete: ${res.created} created, ${res.updated} updated, ${res.skipped} skipped.`);
    setEpicPreview(null);
    setEpicText("");
    qc.invalidateQueries({ queryKey: ["library"] });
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
          <h2 className="text-sm font-semibold text-white">Import Nexus JSON Backup</h2>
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

      {/* Epic Games Import */}
      <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-white">Epic Games Import (Legendary JSON / CSV)</h2>
          <p className="text-xs text-zinc-400 mt-1">
            Run <code className="text-zinc-200">legendary list-games --json</code> or paste CSV (<code>title,developer</code>) below to preview and import Epic games.
          </p>
        </div>
        <div className="flex gap-2 text-xs">
          <select value={epicFormat} onChange={(e) => setEpicFormat(e.target.value as any)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-white">
            <option value="legendary">Legendary JSON</option>
            <option value="json">Generic JSON</option>
            <option value="csv">CSV</option>
          </select>
          <input
            type="file"
            accept=".json,.csv"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (f) setEpicText(await f.text());
            }}
            className="text-xs text-zinc-400"
          />
        </div>
        <textarea
          rows={5}
          value={epicText}
          onChange={(e) => setEpicText(e.target.value)}
          placeholder='[{"app_title": "Alan Wake 2", "app_name": "aw2", "metadata": {"developer": "Remedy"}}]'
          className="w-full rounded-lg border border-zinc-800 bg-zinc-900 p-3 font-mono text-xs text-white"
        />
        <button onClick={handleEpicPreview} className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500">
          Preview Import
        </button>

        {epicPreview && (
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-white">
                Found {epicPreview.total} games ({epicPreview.duplicates} duplicates)
              </span>
              <select value={dupStrategy} onChange={(e) => setDupStrategy(e.target.value as any)} className="rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-white">
                <option value="skip">Skip duplicates</option>
                <option value="update">Update existing</option>
              </select>
            </div>
            <div className="max-h-40 overflow-y-auto space-y-1">
              {epicPreview.games.map((g: any, i: number) => (
                <div key={i} className="flex justify-between text-zinc-300">
                  <span>{g.title}</span>
                  <span className={g.is_duplicate ? "text-amber-400" : "text-emerald-400"}>
                    {g.is_duplicate ? "Duplicate" : "New"}
                  </span>
                </div>
              ))}
            </div>
            <button onClick={handleEpicConfirm} className="rounded-lg bg-emerald-600 px-4 py-2 font-medium text-white">
              Confirm Import
            </button>
          </div>
        )}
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
  const { data: about } = useQuery({
    queryKey: ["system-about"],
    queryFn: () => apiFetch<any>("/system/about"),
  });

  const [appName, setAppName] = useState("");
  const [accent, setAccent] = useState("#6366f1");
  const [timezone, setTimezone] = useState("");
  const [globalSync, setGlobalSync] = useState<boolean | null>(null);
  const [newUsername, setNewUsername] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [clearConfirm, setClearConfirm] = useState("");

  const savePrefs = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/system/preferences", {
      method: "PATCH",
      body: JSON.stringify({
        app_name: appName || prefs?.app_name || "Nexus",
        accent_color: accent,
        timezone: timezone || prefs?.timezone || "UTC",
        global_sync_enabled: globalSync ?? prefs?.global_sync_enabled ?? true,
      }),
    });
    document.documentElement.style.setProperty("--nexus-accent", accent);
    qc.invalidateQueries({ queryKey: ["preferences"] });
    onPrefsUpdated?.();
    setStatusMsg("Preferences saved.");
  };

  const handleUpdateAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMsg(null);
    try {
      if (newUsername.trim()) {
        await apiFetch("/auth/me", { method: "PATCH", body: JSON.stringify({ username: newUsername.trim() }) });
        setNewUsername("");
      }
      if (currentPassword && newPassword) {
        await apiFetch("/auth/change-password", {
          method: "POST",
          body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
        });
        setCurrentPassword("");
        setNewPassword("");
      }
      qc.invalidateQueries({ queryKey: ["auth-me"] });
      setStatusMsg("Account updated.");
    } catch (err: any) {
      setStatusMsg(err.message || "Failed to update account");
    }
  };

  const handleClearArtworkCache = async () => {
    const res = await apiFetch<any>("/system/cache/clear-artwork", { method: "POST" });
    setStatusMsg(`Removed ${res.removed_files} unreferenced cached artwork files.`);
  };

  const handleClearAllData = async () => {
    if (clearConfirm !== "CONFIRM_CLEAR_ALL") {
      setStatusMsg("Type CONFIRM_CLEAR_ALL to confirm clearing all data.");
      return;
    }
    await apiFetch("/system/clear-all-data", {
      method: "POST",
      body: JSON.stringify({ confirmation: "CONFIRM_CLEAR_ALL" }),
    });
    setClearConfirm("");
    qc.invalidateQueries();
    setStatusMsg("All library items, collections, and activity history have been cleared.");
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Settings & Administration</h1>
        <p className="text-xs text-zinc-400">All personal preferences, synchronization, account security, and data management.</p>
      </div>

      {statusMsg && <div className="rounded-xl border border-indigo-500/30 bg-indigo-500/10 px-4 py-2.5 text-xs text-indigo-200">{statusMsg}</div>}

      {isNativeApp() && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Mobile Server Connection</h2>
          <p className="text-xs text-zinc-400">
            {getServerNameSync() ? (
              <>
                Server: <strong className="text-zinc-200">{getServerNameSync()}</strong> ·{" "}
              </>
            ) : null}
            URL: <code className="text-zinc-200">{getServerUrlSync() || "Not set"}</code>
          </p>
          <button
            type="button"
            onClick={() => saveServerUrl("")}
            className="min-h-[40px] rounded-lg border border-zinc-700 bg-zinc-900 px-3.5 py-2 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
          >
            Change / Disconnect Server URL
          </button>
        </div>
      )}

      <form onSubmit={savePrefs} className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
        <h2 className="text-sm font-semibold text-white">General & Appearance</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Application Name</label>
            <input value={appName} onChange={(e) => setAppName(e.target.value)} placeholder={prefs?.app_name || "Nexus"} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Timezone</label>
            <input value={timezone} onChange={(e) => setTimezone(e.target.value)} placeholder={prefs?.timezone || "UTC"} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Accent Color</label>
            <input type="color" value={accent} onChange={(e) => setAccent(e.target.value)} className="h-9 w-16 rounded border border-zinc-800 bg-zinc-900" />
          </div>
          <label className="flex items-center gap-2 text-xs text-zinc-300 pt-5 cursor-pointer">
            <input
              type="checkbox"
              checked={globalSync ?? prefs?.global_sync_enabled ?? true}
              onChange={(e) => setGlobalSync(e.target.checked)}
            />
            Enable Background Synchronization Globally
          </label>
        </div>
        <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white">
          Save Preferences
        </button>
      </form>

      <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
        <h2 className="text-sm font-semibold text-white">Synchronization Controls</h2>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={async () => {
              const r = await apiFetch<any>("/system/sync-all", { method: "POST" });
              setStatusMsg(`Synchronized ${r.synced} provider(s).`);
              qc.invalidateQueries();
            }}
            className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Synchronize All Providers
          </button>
          <button
            onClick={async () => {
              await apiFetch("/system/pause-all?paused=true", { method: "POST" });
              setStatusMsg("All providers paused.");
            }}
            className="rounded-lg border border-zinc-700 px-3.5 py-2 text-xs text-zinc-300 hover:bg-zinc-800"
          >
            Pause All Providers
          </button>
        </div>
      </div>

      <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-white">Account & Security</h2>
          <p className="text-xs text-zinc-400">Signed in as <strong className="text-zinc-200">{me?.username || "—"}</strong></p>
        </div>
        <form onSubmit={handleUpdateAccount} className="flex flex-wrap items-end gap-3">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">New Username (optional)</label>
            <input value={newUsername} onChange={(e) => setNewUsername(e.target.value)} placeholder={me?.username} className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Current Password</label>
            <input type="password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">New Password</label>
            <input type="password" minLength={6} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
          </div>
          <button type="submit" className="rounded-lg bg-zinc-800 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-700">
            Update Account
          </button>
        </form>
      </div>

      <div className="rounded-2xl border border-rose-500/20 bg-[#111115] p-5 space-y-4">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-rose-400" /> Data Management
        </h2>
        <div className="flex flex-wrap gap-3">
          <button onClick={handleClearArtworkCache} className="rounded-lg border border-zinc-700 px-3.5 py-2 text-xs text-zinc-300 hover:bg-zinc-800">
            Clear Unreferenced Artwork Cache
          </button>
        </div>
        <div className="pt-3 border-t border-zinc-800 space-y-2">
          <p className="text-xs text-zinc-400">Clear All Data: permanently deletes all library items, collections, and activity records from Nexus.</p>
          <div className="flex flex-wrap gap-2">
            <input value={clearConfirm} onChange={(e) => setClearConfirm(e.target.value)} placeholder="Type CONFIRM_CLEAR_ALL" className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white" />
            <button onClick={handleClearAllData} className="flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3.5 py-2 text-xs font-medium text-rose-300 hover:bg-rose-500/25">
              <Trash2 className="h-3.5 w-3.5" /> Clear All Data
            </button>
          </div>
        </div>
      </div>

      {about && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-2 text-xs text-zinc-400">
          <h2 className="text-sm font-semibold text-white">About Nexus</h2>
          <div>Version: <strong className="text-zinc-200">{about.version}</strong> · Migration: <strong className="text-zinc-200">{about.migration_revision}</strong></div>
          <ul className="list-disc list-inside space-y-1 pt-1">
            {about.limitations.map((l: string, i: number) => (
              <li key={i}>{l}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};
