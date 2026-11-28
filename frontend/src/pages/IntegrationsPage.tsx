import React, { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, CheckCircle2, XCircle, Plus, Unplug, Trash2, History, ExternalLink, Layers } from "lucide-react";
import { apiFetch } from "../lib/api";
import { formatDate } from "../lib/format";

export const IntegrationsPage: React.FC = () => {
  const qc = useQueryClient();
  const [ptype, setPtype] = useState<"steam" | "jellyfin" | "komga">("steam");
  const [name, setName] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [steamId, setSteamId] = useState("");
  const [syncInterval, setSyncInterval] = useState(60);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const [selectedLogsConn, setSelectedLogsConn] = useState<string | null>(null);
  const [discovered, setDiscovered] = useState<Record<string, { libraries?: any[]; users?: any[] }>>({});

  const { data: providers } = useQuery({
    queryKey: ["providers"],
    queryFn: () => apiFetch<any[]>("/providers"),
  });

  const { data: jobs } = useQuery({
    queryKey: ["provider-jobs", selectedLogsConn],
    queryFn: () => apiFetch<any[]>(`/providers/${selectedLogsConn}/jobs`),
    enabled: Boolean(selectedLogsConn),
  });

  // Handle Steam OpenID callback query params if redirected back
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const claimedId = params.get("openid.claimed_id");
    if (claimedId) {
      apiFetch<{ steam_id: string }>(`/providers/steam/openid-extract?claimed_id=${encodeURIComponent(claimedId)}`)
        .then((res) => {
          setPtype("steam");
          setSteamId(res.steam_id);
          setStatusMsg(`Steam OpenID verified! SteamID64: ${res.steam_id}. Enter your Steam Web API key to save.`);
          window.history.replaceState({}, "", window.location.pathname);
        })
        .catch(() => {});
    }
  }, []);

  const handleSteamOpenId = async () => {
    const returnTo = `${window.location.origin}/system/integrations`;
    const realm = window.location.origin;
    const res = await apiFetch<{ url: string }>(`/providers/steam/openid-url?return_to=${encodeURIComponent(returnTo)}&realm=${encodeURIComponent(realm)}`);
    window.location.href = res.url;
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMsg(null);
    const credentials: Record<string, string> = {};
    if (apiKey) credentials.api_key = apiKey;
    if (ptype === "steam") credentials.steam_id = steamId;
    if (ptype === "komga" && !apiKey && username) {
      credentials.username = username;
      credentials.password = password;
    }

    await apiFetch("/providers", {
      method: "POST",
      body: JSON.stringify({
        provider_type: ptype,
        name: name || `${ptype.toUpperCase()} Server`,
        base_url: ptype === "steam" ? null : baseUrl,
        credentials,
        sync_interval_minutes: syncInterval,
      }),
    });
    setName("");
    setBaseUrl("");
    setApiKey("");
    setUsername("");
    setPassword("");
    setSteamId("");
    setStatusMsg("Provider connection saved.");
    qc.invalidateQueries({ queryKey: ["providers"] });
  };

  const handleTest = async (id: string) => {
    const res = await apiFetch<any>(`/providers/${id}/test`, { method: "POST" });
    setStatusMsg(`${res.ok ? "Success" : "Failed"}: ${res.message}${res.response_time_ms ? ` (${res.response_time_ms}ms)` : ""}`);
    if (res.ok && res.details) {
      setDiscovered((prev) => ({
        ...prev,
        [id]: { libraries: res.details.libraries || [], users: res.details.users || [] },
      }));
    }
  };

  const handleToggleLibrary = async (conn: any, libName: string) => {
    const current: string[] = conn.config_json?.libraries || [];
    const next = current.includes(libName) ? current.filter((x) => x !== libName) : [...current, libName];
    await apiFetch(`/providers/${conn.id}`, {
      method: "PATCH",
      body: JSON.stringify({ config_json: { ...(conn.config_json || {}), libraries: next } }),
    });
    qc.invalidateQueries({ queryKey: ["providers"] });
  };

  const handleSelectJellyfinUser = async (conn: any, jfUserId: string) => {
    await apiFetch(`/providers/${conn.id}`, {
      method: "PATCH",
      body: JSON.stringify({ config_json: { ...(conn.config_json || {}), jellyfin_user_id: jfUserId } }),
    });
    qc.invalidateQueries({ queryKey: ["providers"] });
  };

  const handleSync = async (id: string) => {
    setStatusMsg("Synchronizing...");
    const res = await apiFetch<any>(`/providers/${id}/sync`, { method: "POST" });
    setStatusMsg(`Sync ${res.status}: ${res.items_processed} items (${res.items_created} new, ${res.items_updated} updated)`);
    qc.invalidateQueries({ queryKey: ["providers"] });
    qc.invalidateQueries({ queryKey: ["library"] });
    if (selectedLogsConn === id) {
      qc.invalidateQueries({ queryKey: ["provider-jobs", id] });
    }
  };

  const handleDisconnect = async (id: string) => {
    await apiFetch(`/providers/${id}/disconnect`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["providers"] });
  };

  const handleDelete = async (id: string) => {
    await apiFetch(`/providers/${id}`, { method: "DELETE" });
    if (selectedLogsConn === id) setSelectedLogsConn(null);
    qc.invalidateQueries({ queryKey: ["providers"] });
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Integrations</h1>
        <p className="text-xs text-zinc-400">
          Connect Steam, Jellyfin, and Komga. Credentials are encrypted server-side and never exposed to the browser.
        </p>
      </div>

      {statusMsg && (
        <div className="rounded-xl border border-indigo-500/30 bg-indigo-500/10 px-4 py-3 text-xs text-indigo-200">{statusMsg}</div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <form onSubmit={handleAdd} className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Plus className="h-4 w-4 text-indigo-400" /> Add Provider Connection
          </h2>
          <div className="grid grid-cols-3 gap-2 text-xs">
            {(["steam", "jellyfin", "komga"] as const).map((t) => (
              <button
                type="button"
                key={t}
                onClick={() => setPtype(t)}
                className={`rounded-lg py-2 font-medium uppercase border ${
                  ptype === t ? "border-indigo-500 bg-indigo-500/15 text-indigo-300" : "border-zinc-800 bg-zinc-900 text-zinc-400"
                }`}
              >
                {t}
              </button>
            ))}
          </div>

          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Connection Name (e.g. Home Jellyfin)"
            className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white"
          />

          {ptype !== "steam" && (
            <input
              required
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder={ptype === "jellyfin" ? "Server URL (e.g. http://192.168.1.50:8096)" : "Server URL (e.g. http://192.168.1.50:25600)"}
              className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white"
            />
          )}

          {ptype === "steam" && (
            <div className="space-y-2">
              <div className="flex gap-2">
                <input
                  required
                  value={steamId}
                  onChange={(e) => setSteamId(e.target.value)}
                  placeholder="SteamID64 (e.g. 76561198...)"
                  className="flex-1 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white"
                />
                <button
                  type="button"
                  onClick={handleSteamOpenId}
                  className="flex items-center gap-1 rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-2 text-xs text-zinc-200 hover:bg-zinc-700"
                >
                  <ExternalLink className="h-3 w-3" /> OpenID
                </button>
              </div>
              <p className="text-[11px] text-zinc-500">Steam OpenID verifies your SteamID64; a Steam Web API key is still needed for library sync.</p>
            </div>
          )}

          <input
            required={ptype !== "komga" || !username}
            type="password"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={ptype === "komga" ? "API Key (or leave blank to use Basic Auth below)" : "API Key / Access Token"}
            className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white"
          />

          {ptype === "komga" && !apiKey && (
            <div className="grid grid-cols-2 gap-2">
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Komga Username"
                className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Komga Password"
                className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white"
              />
            </div>
          )}

          <div className="flex items-center justify-between text-xs text-zinc-400">
            <span>Auto-Sync Frequency</span>
            <select
              value={syncInterval}
              onChange={(e) => setSyncInterval(Number(e.target.value))}
              className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-white"
            >
              <option value={0}>Manual only</option>
              <option value={15}>Every 15 minutes</option>
              <option value={60}>Every hour</option>
              <option value={360}>Every 6 hours</option>
              <option value={1440}>Daily</option>
            </select>
          </div>

          <button type="submit" className="w-full rounded-lg bg-indigo-600 py-2 text-xs font-medium text-white hover:bg-indigo-500">
            Save Connection
          </button>
        </form>

        <div className="space-y-3">
          {(providers || []).map((p) => {
            const disc = discovered[p.id];
            return (
              <div key={p.id} className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-semibold text-white text-sm">{p.name}</div>
                    <div className="text-[11px] text-zinc-500 uppercase">
                      {p.provider_type} {p.base_url ? `· ${p.base_url}` : ""} · Every {p.sync_interval_minutes}m
                    </div>
                  </div>
                  {p.last_sync_status === "completed" ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  ) : p.last_sync_status === "failed" ? (
                    <XCircle className="h-4 w-4 text-rose-400" />
                  ) : null}
                </div>

                <div className="text-xs text-zinc-400">Last Sync: {formatDate(p.last_sync_at)}</div>
                {p.last_error && <div className="text-xs text-rose-400">{p.last_error}</div>}

                {/* Discovered Jellyfin users & libraries */}
                {disc?.users && disc.users.length > 0 && (
                  <div className="pt-2 border-t border-zinc-800/70 space-y-1.5">
                    <label className="text-[11px] text-zinc-400 block">Jellyfin User Account</label>
                    <select
                      value={p.config_json?.jellyfin_user_id || ""}
                      onChange={(e) => handleSelectJellyfinUser(p, e.target.value)}
                      className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1 text-xs text-white"
                    >
                      <option value="">Default User</option>
                      {disc.users.map((u: any) => (
                        <option key={u.id} value={u.id}>{u.name}</option>
                      ))}
                    </select>
                  </div>
                )}

                {disc?.libraries && disc.libraries.length > 0 && (
                  <div className="pt-2 border-t border-zinc-800/70 space-y-1.5">
                    <div className="flex items-center gap-1.5 text-[11px] text-zinc-400">
                      <Layers className="h-3 w-3" /> Libraries to Sync (leave all unchecked to sync all)
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {disc.libraries.map((lib: any) => {
                        const active = (p.config_json?.libraries || []).includes(lib.name);
                        return (
                          <button
                            key={lib.id}
                            type="button"
                            onClick={() => handleToggleLibrary(p, lib.name)}
                            className={`rounded-md px-2 py-1 text-[11px] border ${
                              active ? "border-indigo-500 bg-indigo-500/20 text-indigo-300" : "border-zinc-800 bg-zinc-900 text-zinc-400"
                            }`}
                          >
                            {lib.name}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap gap-2 pt-1">
                  <button onClick={() => handleTest(p.id)} className="rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 hover:bg-zinc-800">
                    Test & Discover
                  </button>
                  <button onClick={() => handleSync(p.id)} className="flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs text-white hover:bg-indigo-500">
                    <RefreshCw className="h-3 w-3" /> Sync Now
                  </button>
                  <button
                    onClick={() => setSelectedLogsConn(selectedLogsConn === p.id ? null : p.id)}
                    className="flex items-center gap-1 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800"
                  >
                    <History className="h-3 w-3" /> Logs
                  </button>
                  {!p.is_disconnected && (
                    <button onClick={() => handleDisconnect(p.id)} className="flex items-center gap-1 rounded-lg border border-zinc-800 px-3 py-1.5 text-xs text-zinc-400 hover:text-amber-300">
                      <Unplug className="h-3 w-3" /> Disconnect
                    </button>
                  )}
                  <button onClick={() => handleDelete(p.id)} className="flex items-center gap-1 rounded-lg border border-zinc-800 px-2.5 py-1.5 text-xs text-zinc-500 hover:text-rose-400" title="Remove connection">
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {selectedLogsConn && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Synchronization History & Sanitized Logs</h2>
          <div className="space-y-3 max-h-80 overflow-y-auto">
            {(jobs || []).map((j) => (
              <div key={j.id} className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-3 text-xs space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-zinc-200 uppercase">{j.status} · {j.sync_mode}</span>
                  <span className="text-zinc-500">{formatDate(j.started_at)}</span>
                </div>
                <div className="text-zinc-400">
                  Processed: {j.items_processed} · Created: {j.items_created} · Updated: {j.items_updated}
                </div>
                {j.error_summary && <div className="text-rose-400">{j.error_summary}</div>}
                <div className="space-y-1 pt-1 border-t border-zinc-800/60 font-mono text-[11px] text-zinc-400">
                  {j.logs.map((l: any, idx: number) => (
                    <div key={idx}>[{l.level.toUpperCase()}] {l.message}</div>
                  ))}
                </div>
              </div>
            ))}
            {(!jobs || jobs.length === 0) && <p className="text-xs text-zinc-500">No sync jobs recorded yet.</p>}
          </div>
        </div>
      )}
    </div>
  );
};
