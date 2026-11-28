import React, { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  RefreshCw,
  CheckCircle2,
  XCircle,
  Plus,
  Unplug,
  Trash2,
  History,
  ExternalLink,
  Layers,
  Pause,
  Play,
  Eye,
  EyeOff,
  Info,
  Edit3,
  ShieldCheck,
} from "lucide-react";
import { EpicIntegration } from "../components/EpicIntegration";
import { apiFetch } from "../lib/api";
import { formatDate } from "../lib/format";

export const IntegrationsPage: React.FC = () => {
  const qc = useQueryClient();
  const [ptype, setPtype] = useState<"steam" | "jellyfin" | "komga">("steam");
  const [editingConnId, setEditingConnId] = useState<string | null>(null);

  const [baseUrl, setBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [showApiKey, setShowApiKey] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [steamId, setSteamId] = useState("");
  const [syncInterval, setSyncInterval] = useState(30);

  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testResult, setTestResult] = useState<any | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [selectedLogsConn, setSelectedLogsConn] = useState<string | null>(null);
  const [diagResult, setDiagResult] = useState<Record<string, any>>({});

  const { data: providers } = useQuery({
    queryKey: ["providers"],
    queryFn: () => apiFetch<any[]>("/providers"),
  });

  const { data: allLibs } = useQuery({
    queryKey: ["provider-libraries-all"],
    queryFn: () => apiFetch<any[]>("/providers/libraries?include_hidden=true"),
  });

  const { data: jobs } = useQuery({
    queryKey: ["provider-jobs", selectedLogsConn],
    queryFn: () => apiFetch<any[]>(`/providers/${selectedLogsConn}/jobs`),
    enabled: Boolean(selectedLogsConn),
  });

  // Server-side Steam OpenID assertion verification on redirect return
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("openid.claimed_id")) {
      const openidPayload: Record<string, string> = {};
      params.forEach((v, k) => {
        if (k.startsWith("openid.")) openidPayload[k] = v;
      });
      apiFetch<{ steam_id: string; verified: boolean }>("/providers/steam/openid-verify", {
        method: "POST",
        body: JSON.stringify(openidPayload),
      })
        .then((res) => {
          setPtype("steam");
          setSteamId(res.steam_id);
          setStatusMsg(`Steam OpenID verified! SteamID64: ${res.steam_id}. Enter your Steam Web API key and click Test Connection.`);
          window.history.replaceState({}, "", window.location.pathname);
        })
        .catch((err) => {
          setErrorMsg(err.message || "Steam OpenID verification failed.");
          window.history.replaceState({}, "", window.location.pathname);
        });
    }
  }, []);

  const resetForm = () => {
    setEditingConnId(null);
    setBaseUrl("");
    setApiKey("");
    setUsername("");
    setPassword("");
    setSteamId("");
    setSyncInterval(30);
    setTestResult(null);
  };

  const handleSteamOpenId = async () => {
    const returnTo = `${window.location.origin}/system/integrations`;
    const realm = window.location.origin;
    const res = await apiFetch<{ url: string }>(`/providers/steam/openid-url?return_to=${encodeURIComponent(returnTo)}&realm=${encodeURIComponent(realm)}`);
    window.location.href = res.url;
  };

  const buildCredentialsPayload = async (): Promise<Record<string, string>> => {
    const credentials: Record<string, string> = {};
    if (ptype === "jellyfin" && !apiKey.trim() && username.trim() && password) {
      const tokenRes = await apiFetch<{ access_token: string; jellyfin_user_id: string }>("/providers/jellyfin/auth-token", {
        method: "POST",
        body: JSON.stringify({ base_url: baseUrl.trim(), username: username.trim(), password }),
      });
      credentials.access_token = tokenRes.access_token;
      credentials.jellyfin_user_id = tokenRes.jellyfin_user_id;
    } else {
      if (apiKey.trim()) credentials.api_key = apiKey.trim();
      if (ptype === "steam" && steamId.trim()) credentials.steam_id = steamId.trim();
      if (ptype === "komga" && !apiKey.trim() && username.trim()) {
        credentials.username = username.trim();
        credentials.password = password;
      }
    }
    return credentials;
  };

  const handleTestDraft = async () => {
    setErrorMsg(null);
    setStatusMsg(null);
    setTestResult(null);
    setTesting(true);
    try {
      const credentials = await buildCredentialsPayload();
      const res = await apiFetch<any>("/providers/test-draft", {
        method: "POST",
        body: JSON.stringify({
          provider_type: ptype,
          base_url: ptype === "steam" ? null : baseUrl.trim(),
          credentials,
        }),
      });
      setTestResult(res);
      if (res.ok && ptype === "steam" && res.details?.steam_id) {
        setSteamId(String(res.details.steam_id));
      }
      if (!res.ok) {
        setErrorMsg(res.message);
      }
    } catch (err: any) {
      setErrorMsg(err.message || "Connection test failed");
    } finally {
      setTesting(false);
    }
  };

  const handleConnectAndSync = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    setSaving(true);
    try {
      const credentials = await buildCredentialsPayload();
      let savedConn: any;

      if (editingConnId) {
        savedConn = await apiFetch(`/providers/${editingConnId}`, {
          method: "PATCH",
          body: JSON.stringify({
            base_url: ptype === "steam" ? null : baseUrl.trim(),
            credentials: Object.keys(credentials).length > 0 ? credentials : undefined,
            sync_interval_minutes: syncInterval,
          }),
        });
        setStatusMsg(`Updated ${savedConn.name} credentials. Synchronizing...`);
      } else {
        savedConn = await apiFetch("/providers", {
          method: "POST",
          body: JSON.stringify({
            provider_type: ptype,
            base_url: ptype === "steam" ? null : baseUrl.trim(),
            credentials,
            sync_interval_minutes: syncInterval,
          }),
        });
        setStatusMsg(`Connected ${savedConn.name}. Importing library...`);
      }

      const syncRes = await apiFetch<any>(`/providers/${savedConn.id}/sync`, { method: "POST" });
      setStatusMsg(
        `${savedConn.name} connected & synced (${syncRes.status}): ${syncRes.items_processed} items (${syncRes.items_created} new, ${syncRes.items_updated} updated).`
      );
      resetForm();
      qc.invalidateQueries({ queryKey: ["providers"] });
      qc.invalidateQueries({ queryKey: ["provider-libraries"] });
      qc.invalidateQueries({ queryKey: ["provider-libraries-all"] });
      qc.invalidateQueries({ queryKey: ["library"] });
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to save connection");
    } finally {
      setSaving(false);
    }
  };

  const startEditingConnection = (conn: any) => {
    setEditingConnId(conn.id);
    setPtype(conn.provider_type);
    setBaseUrl(conn.base_url || "");
    setSteamId(conn.steam_id || "");
    setApiKey("");
    setUsername("");
    setPassword("");
    setSyncInterval(conn.sync_interval_minutes ?? 60);
    setTestResult(null);
    setErrorMsg(null);
    setStatusMsg(`Editing ${conn.name}. Enter updated credentials and click Test Connection.`);
  };

  const handleTestSaved = async (id: string) => {
    setErrorMsg(null);
    const res = await apiFetch<any>(`/providers/${id}/test`, { method: "POST" });
    if (res.ok) {
      setStatusMsg(`${res.message}${res.response_time_ms ? ` (${res.response_time_ms}ms)` : ""}`);
    } else {
      setErrorMsg(res.message);
    }
  };

  const handleSync = async (id: string) => {
    setErrorMsg(null);
    setStatusMsg("Synchronizing...");
    const res = await apiFetch<any>(`/providers/${id}/sync`, { method: "POST" });
    if (res.status === "failed") {
      setErrorMsg(res.error_summary || "Synchronization failed");
    } else {
      setStatusMsg(`Sync ${res.status}: ${res.items_processed} items (${res.items_created} new, ${res.items_updated} updated)`);
    }
    qc.invalidateQueries({ queryKey: ["providers"] });
    qc.invalidateQueries({ queryKey: ["provider-libraries"] });
    qc.invalidateQueries({ queryKey: ["provider-libraries-all"] });
    qc.invalidateQueries({ queryKey: ["library"] });
    if (selectedLogsConn === id) qc.invalidateQueries({ queryKey: ["provider-jobs", id] });
  };

  const handleTogglePause = async (conn: any) => {
    await apiFetch(`/providers/${conn.id}`, { method: "PATCH", body: JSON.stringify({ is_paused: !conn.is_paused }) });
    qc.invalidateQueries({ queryKey: ["providers"] });
  };

  const handleDisconnect = async (id: string) => {
    await apiFetch(`/providers/${id}/disconnect`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["providers"] });
  };

  const handleClearProviderData = async (conn: any) => {
    if (!window.confirm(`Remove all imported items from "${conn.name}"? Local manual items remain intact.`)) return;
    await apiFetch(`/providers/${conn.id}/clear-data`, {
      method: "POST",
      body: JSON.stringify({ confirmation: "CONFIRM_CLEAR_PROVIDER" }),
    });
    qc.invalidateQueries({ queryKey: ["library"] });
    setStatusMsg(`Cleared imported items for ${conn.name}.`);
  };

  const handleDelete = async (id: string) => {
    await apiFetch(`/providers/${id}`, { method: "DELETE" });
    if (selectedLogsConn === id) setSelectedLogsConn(null);
    qc.invalidateQueries({ queryKey: ["providers"] });
    qc.invalidateQueries({ queryKey: ["provider-libraries"] });
  };

  const toggleLibraryHidden = async (lib: any) => {
    await apiFetch(`/providers/libraries/${lib.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_hidden: !lib.is_hidden }),
    });
    qc.invalidateQueries({ queryKey: ["provider-libraries"] });
    qc.invalidateQueries({ queryKey: ["provider-libraries-all"] });
  };

  const toggleLibrarySync = async (lib: any) => {
    await apiFetch(`/providers/libraries/${lib.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_sync_enabled: !lib.is_sync_enabled }),
    });
    qc.invalidateQueries({ queryKey: ["provider-libraries-all"] });
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Integrations</h1>
        <p className="text-xs text-zinc-400">
          Connect Steam, Epic Games, Jellyfin, and Komga directly through Nexus. Test your credentials to verify account &amp; library access before connecting.
        </p>
      </div>

      {statusMsg && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200">{statusMsg}</div>
      )}
      {errorMsg && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">{errorMsg}</div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="space-y-4">
          <form onSubmit={handleConnectAndSync} autoComplete="off" className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <Plus className="h-4 w-4 text-indigo-400" />
                {editingConnId ? "Edit Provider Credentials" : "Connect Provider"}
              </h2>
              {editingConnId && (
                <button type="button" onClick={resetForm} className="text-xs text-zinc-400 hover:text-white">
                  Cancel Edit
                </button>
              )}
            </div>

            {!editingConnId && (
              <div className="grid grid-cols-3 gap-2 text-xs">
                {(["steam", "jellyfin", "komga"] as const).map((t) => (
                  <button
                    type="button"
                    key={t}
                    onClick={() => {
                      setPtype(t);
                      setSyncInterval(t === "steam" ? 30 : 60);
                      setTestResult(null);
                      setErrorMsg(null);
                    }}
                    className={`rounded-lg py-2 font-medium uppercase border ${
                      ptype === t ? "border-indigo-500 bg-indigo-500/15 text-indigo-300" : "border-zinc-800 bg-zinc-900 text-zinc-400"
                    }`}
                  >
                    {t}
                  </button>
                ))}
              </div>
            )}

            {ptype !== "steam" && (
              <div>
                <label htmlFor="nexus_media_server_url" className="mb-1 block text-xs text-zinc-400">
                  {ptype === "jellyfin" ? "Jellyfin Server URL" : "Komga Server URL"}
                </label>
                <input
                  id="nexus_media_server_url"
                  name="nexus_media_server_url"
                  autoComplete="off"
                  required
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  placeholder={ptype === "jellyfin" ? "http://192.168.1.50:8096" : "http://192.168.1.50:25600"}
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white"
                />
              </div>
            )}

            {ptype === "steam" && (
              <div>
                <label htmlFor="nexus_steam_identifier" className="mb-1 block text-xs text-zinc-400">
                  SteamID64 or Steam Profile URL
                </label>
                <div className="flex gap-2">
                  <input
                    id="nexus_steam_identifier"
                    name="nexus_steam_identifier"
                    autoComplete="off"
                    required
                    value={steamId}
                    onChange={(e) => setSteamId(e.target.value)}
                    placeholder="76561198012345678 or https://steamcommunity.com/id/..."
                    className="flex-1 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white"
                  />
                  <button
                    type="button"
                    onClick={handleSteamOpenId}
                    className="flex items-center gap-1 rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-2 text-xs text-zinc-200 hover:bg-zinc-700"
                  >
                    <ExternalLink className="h-3 w-3" /> Link Steam
                  </button>
                </div>
              </div>
            )}

            <div>
              <label htmlFor="nexus_provider_api_key" className="mb-1 block text-xs text-zinc-400">
                {ptype === "steam" ? "Steam Web API Key" : "API Key / Access Token"}
              </label>
              <div className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2">
                <input
                  id="nexus_provider_api_key"
                  name="nexus_provider_api_key"
                  autoComplete="new-password"
                  required={ptype === "steam" && !editingConnId}
                  type={showApiKey ? "text" : "password"}
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder={editingConnId ? "Leave blank to keep existing key" : ptype === "steam" ? "32-character Steam Web API Key" : "API Key (or use Username/Password below)"}
                  className="w-full bg-transparent text-xs text-white focus:outline-none"
                />
                <button type="button" onClick={() => setShowApiKey((v) => !v)} className="text-zinc-500 hover:text-zinc-200" title="Show/Hide API key">
                  {showApiKey ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                </button>
              </div>
            </div>

            {ptype !== "steam" && !apiKey && (
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="nexus_media_username" className="mb-1 block text-xs text-zinc-400">Username</label>
                  <input
                    id="nexus_media_username"
                    name="nexus_media_username"
                    autoComplete="off"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder={`${ptype} username`}
                    className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white"
                  />
                </div>
                <div>
                  <label htmlFor="nexus_media_password" className="mb-1 block text-xs text-zinc-400">Password</label>
                  <input
                    id="nexus_media_password"
                    name="nexus_media_password"
                    autoComplete="new-password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={`${ptype} password`}
                    className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white"
                  />
                </div>
              </div>
            )}

            <div className="flex items-center justify-between text-xs text-zinc-400">
              <span>Automatic Sync Interval</span>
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

            {/* Verification Preview Card */}
            {testResult && (
              <div className={`rounded-xl border p-4 text-xs space-y-2 ${testResult.ok ? "border-emerald-500/30 bg-emerald-500/10" : "border-rose-500/30 bg-rose-500/10"}`}>
                <div className="flex items-center gap-3">
                  {testResult.details?.avatar && (
                    <img src={testResult.details.avatar} alt="Steam avatar" className="h-10 w-10 rounded-lg border border-zinc-700" />
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold text-white flex items-center gap-1.5">
                      {testResult.ok ? <ShieldCheck className="h-4 w-4 text-emerald-400" /> : <XCircle className="h-4 w-4 text-rose-400" />}
                      {testResult.details?.persona_name || testResult.details?.server_name || ptype.toUpperCase()}
                    </div>
                    <div className="text-zinc-300">{testResult.message}</div>
                    {testResult.details?.steam_id && (
                      <div className="text-[11px] text-zinc-400 font-mono">SteamID64: {testResult.details.steam_id}</div>
                    )}
                  </div>
                </div>
                {testResult.details?.libraries && testResult.details.libraries.length > 0 && (
                  <div className="text-[11px] text-zinc-300">
                    Discovered Libraries: {testResult.details.libraries.map((l: any) => l.name).join(", ")}
                  </div>
                )}
                {testResult.details?.sanitized_debug && (
                  <details className="text-[11px] text-zinc-400">
                    <summary className="cursor-pointer hover:text-zinc-200">Technical Details</summary>
                    <div className="mt-1 font-mono">{testResult.details.sanitized_debug}</div>
                  </details>
                )}
              </div>
            )}

            <div className="flex gap-2">
              <button
                type="button"
                disabled={testing}
                onClick={handleTestDraft}
                className="flex-1 rounded-lg border border-zinc-700 bg-zinc-900 py-2 text-xs font-medium text-zinc-200 hover:bg-zinc-800 disabled:opacity-50"
              >
                {testing ? "Testing..." : "Test Connection"}
              </button>
              <button
                type="submit"
                disabled={saving}
                className="flex-1 rounded-lg bg-indigo-600 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
              >
                {saving ? "Connecting..." : editingConnId ? "Save & Sync" : `Connect ${ptype.charAt(0).toUpperCase() + ptype.slice(1)}`}
              </button>
            </div>
          </form>

          {/* Setup Instructions */}
          <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 text-xs text-zinc-400 space-y-2">
            <div className="flex items-center gap-1.5 font-semibold text-zinc-200">
              <Info className="h-4 w-4 text-indigo-400" />
              {ptype === "steam" ? "Steam Setup Instructions" : ptype === "jellyfin" ? "Jellyfin Setup Instructions" : "Komga Setup Instructions"}
            </div>
            {ptype === "steam" && (
              <ol className="list-decimal list-inside space-y-1">
                <li>Visit <span className="text-zinc-200">https://steamcommunity.com/dev/apikey</span> to obtain a Steam Web API key.</li>
                <li>Paste your 17-digit SteamID64, Steam profile URL, or click <strong>Link Steam</strong>.</li>
                <li>Set Steam Profile &amp; Game Details privacy to <strong>Public</strong>.</li>
                <li>Click <strong>Test Connection</strong> to verify account &amp; library access, then click <strong>Connect Steam</strong>.</li>
              </ol>
            )}
            {ptype === "jellyfin" && (
              <ol className="list-decimal list-inside space-y-1">
                <li>Enter your Jellyfin server URL (local IP or remote HTTPS URL).</li>
                <li>Provide an API key or username/password (exchanged for an authorized token; password is never stored).</li>
                <li>Click <strong>Test Connection</strong>, then <strong>Connect Jellyfin</strong> to discover libraries.</li>
              </ol>
            )}
            {ptype === "komga" && (
              <ol className="list-decimal list-inside space-y-1">
                <li>In Komga → <strong>Account Settings → API Keys</strong>, generate a key named <em>Nexus</em>.</li>
                <li>Enter your Komga URL and API key (sent via <code>X-API-Key</code>).</li>
                <li>Click <strong>Test Connection</strong>, then <strong>Connect Komga</strong> to discover libraries.</li>
              </ol>
            )}
          </div>
        </div>

        <div className="space-y-3">
          {(providers || []).filter((p) => p.provider_type !== "epic").map((p) => {
            const connLibs = (allLibs || []).filter((l) => l.provider_connection_id === p.id);
            return (
              <div key={p.id} className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-semibold text-white text-sm">{p.name}</div>
                    <div className="text-[11px] text-zinc-500 uppercase">
                      {p.provider_type} {p.steam_id ? `· ${p.steam_id}` : p.base_url ? `· ${p.base_url}` : ""} · Every {p.sync_interval_minutes}m
                    </div>
                  </div>
                  {p.last_sync_status === "completed" ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  ) : p.last_sync_status === "failed" ? (
                    <XCircle className="h-4 w-4 text-rose-400" />
                  ) : null}
                </div>

                <div className="text-xs text-zinc-400">
                  Last Sync: {formatDate(p.last_sync_at)} {p.is_paused && <span className="ml-2 text-amber-400">(Paused)</span>}
                </div>
                {p.last_error && <div className="text-xs text-rose-400">{p.last_error}</div>}

                {diagResult[p.id] && (
                  <div className="rounded-xl border border-zinc-800 bg-zinc-900/70 p-3 text-[11px] grid grid-cols-2 sm:grid-cols-3 gap-2">
                    <div>Server: <strong className={diagResult[p.id].server?.ok ? "text-emerald-400" : "text-rose-400"}>{diagResult[p.id].server?.ok ? `v${diagResult[p.id].server.version}` : "Fail"}</strong></div>
                    <div>User: <strong className={diagResult[p.id].user?.ok ? "text-emerald-400" : "text-rose-400"}>{diagResult[p.id].user?.name || "Fail"}</strong></div>
                    <div>Libraries: <strong className="text-zinc-200">{diagResult[p.id].libraries?.count ?? 0}</strong></div>
                    <div>Resume: <strong className={diagResult[p.id].resume?.ok ? "text-emerald-400" : "text-rose-400"}>{diagResult[p.id].resume?.ok ? `${diagResult[p.id].resume.count} items` : "Error"}</strong></div>
                    <div>Next Up: <strong className={diagResult[p.id].next_up?.ok ? "text-emerald-400" : "text-rose-400"}>{diagResult[p.id].next_up?.ok ? `${diagResult[p.id].next_up.count} items` : "Error"}</strong></div>
                    <div>Sessions: <strong className={diagResult[p.id].sessions?.ok ? "text-emerald-400" : "text-rose-400"}>{diagResult[p.id].sessions?.ok ? `${diagResult[p.id].sessions.count} active` : "Denied"}</strong></div>
                  </div>
                )}

                {connLibs.length > 0 && (
                  <div className="pt-2 border-t border-zinc-800/70 space-y-1.5">
                    <div className="flex items-center gap-1.5 text-[11px] text-zinc-400">
                      <Layers className="h-3 w-3" /> Discovered Libraries (click eye to hide/show in sidebar)
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {connLibs.map((lib) => (
                        <div key={lib.id} className="flex items-center gap-1 rounded-md border border-zinc-800 bg-zinc-900 px-2 py-1 text-[11px]">
                          <button onClick={() => toggleLibrarySync(lib)} className={lib.is_sync_enabled ? "text-zinc-200" : "text-zinc-500 line-through"}>
                            {lib.display_name} ({lib.item_count})
                          </button>
                          <button onClick={() => toggleLibraryHidden(lib)} className="text-zinc-500 hover:text-white" title={lib.is_hidden ? "Show in sidebar" : "Hide from sidebar"}>
                            {lib.is_hidden ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap gap-2 pt-1">
                  <button onClick={() => startEditingConnection(p)} className="flex items-center gap-1 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 hover:bg-zinc-800">
                    <Edit3 className="h-3 w-3" /> Edit Credentials
                  </button>
                  <button onClick={() => handleTestSaved(p.id)} className="rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 hover:bg-zinc-800">
                    Test
                  </button>
                  {p.provider_type === "jellyfin" && (
                    <button
                      onClick={async () => {
                        const res = await apiFetch<any>(`/providers/${p.id}/diagnose`, { method: "POST" });
                        setDiagResult((prev) => ({ ...prev, [p.id]: res }));
                      }}
                      className="rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-indigo-300 hover:bg-zinc-800"
                    >
                      Diagnose
                    </button>
                  )}
                  <button onClick={() => handleSync(p.id)} className="flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs text-white hover:bg-indigo-500">
                    <RefreshCw className="h-3 w-3" /> Sync Now
                  </button>
                  <button onClick={() => handleTogglePause(p)} className="flex items-center gap-1 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800">
                    {p.is_paused ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />} {p.is_paused ? "Resume" : "Pause"}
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
                  <button onClick={() => handleClearProviderData(p)} className="rounded-lg border border-zinc-800 px-2.5 py-1.5 text-xs text-zinc-400 hover:text-rose-300">
                    Clear Imported
                  </button>
                  <button onClick={() => handleDelete(p.id)} className="rounded-lg border border-zinc-800 px-2.5 py-1.5 text-xs text-zinc-500 hover:text-rose-400" title="Remove connection">
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
            );
          })}
          {(!providers || providers.length === 0) && (
            <div className="rounded-2xl border border-dashed border-zinc-800 p-8 text-center text-xs text-zinc-500">
              No providers connected yet. Configure Steam, Jellyfin, or Komga on the left.
            </div>
          )}

          <EpicIntegration connections={(providers || []).filter(p => p.provider_type === "epic")} />
        </div>
      </div>

      {selectedLogsConn && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Synchronization History &amp; Sanitized Logs</h2>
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
