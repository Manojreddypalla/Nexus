import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../lib/api";
import { formatDate, formatDurationFull } from "../lib/format";

const button = "rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs text-white disabled:opacity-40";

export const EpicIntegration: React.FC<{ connections: any[] }> = ({ connections }) => {
  const qc = useQueryClient();
  const [auth, setAuth] = useState<{ attempt: string; url: string } | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const perform = async (action: () => Promise<void>) => {
    setBusy(true); setMessage("");
    try { await action(); await qc.invalidateQueries(); }
    catch (error: any) { setMessage(error.message || "Epic request failed. Retry."); }
    finally { setBusy(false); }
  };
  const start = (id?: string) => perform(async () => {
    setAuth(await apiFetch("/providers/epic/auth/start", { method: "POST", body: JSON.stringify({ connection_id: id || null }) }));
    setCode("");
  });
  return <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-5 space-y-4">
    <div className="flex justify-between gap-3"><h2 className="font-semibold text-white">Epic Games</h2>
      <button className={button} disabled={busy} onClick={() => start()}>Connect Epic Games</button></div>
    <p className="text-xs text-zinc-400">Sign in and complete two-factor authentication on Epic’s own website. Nexus stores encrypted tokens and never asks for your Epic password. Automatic sync defaults to every six hours.</p>
    {auth && <form className="space-y-3 rounded-xl border border-indigo-500/30 p-3" onSubmit={e => {
      e.preventDefault(); perform(async () => {
        const result = await apiFetch<any>("/providers/epic/auth/complete", { method: "POST", body: JSON.stringify({ attempt: auth.attempt, code }) });
        setAuth(null); setCode(""); setMessage(`Connected ${result.account.display_name || result.account.id}. Synchronization queued.`);
        await apiFetch(`/providers/epic/${result.id}/sync`, { method: "POST" });
      });
    }}>
      <a className="block text-sm text-indigo-300 underline" href={auth.url} target="_blank" rel="noreferrer">1. Open Epic sign-in</a>
      <p className="text-xs text-zinc-400">After signing in, Epic displays an authorization code or JSON. Paste it here within ten minutes. It is used once and is not saved.</p>
      <label className="block text-xs text-zinc-300">2. Epic authorization code
        <textarea autoComplete="off" value={code} onChange={e => setCode(e.target.value)} className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2 text-white" rows={3} required />
      </label>
      <button disabled={busy || !code.trim()} className={button}>Connect account and synchronize</button>
      <button type="button" onClick={() => { setAuth(null); setCode(""); }} className="ml-3 text-xs text-zinc-400">Cancel</button>
    </form>}
    {message && <p role="status" className="text-xs text-amber-200">{message}</p>}
    {connections.map(connection => <EpicConnection key={connection.id} connection={connection} busy={busy} perform={perform} reauthenticate={() => start(connection.id)} />)}
    <p className="text-xs text-zinc-500">If Epic changes its services, your imported games remain accessible. <a href="/system/import-export" className="text-indigo-300 underline">Legendary JSON import</a> is available as a fallback.</p>
  </div>;
};

const EpicConnection: React.FC<{ connection: any; busy: boolean; perform: (action: () => Promise<void>) => Promise<void>; reauthenticate: () => void }> = ({ connection: c, busy, perform, reauthenticate }) => {
  const { data: status, isError, refetch } = useQuery({ queryKey: ["epic-status", c.id], queryFn: () => apiFetch<any>(`/providers/epic/${c.id}/status`), refetchInterval: 5000 });
  const action = (path: string, body?: any, method = "POST") => perform(async () => {
    const r = await apiFetch<any>(path, { method, ...(body ? { body: JSON.stringify(body) } : {}) });
    if (r.ok === false) throw new Error(r.message);
  });
  return <div className="border-t border-zinc-800 pt-4 space-y-3 text-xs text-zinc-300">
    <div className="font-medium text-white">{status?.account?.display_name || c.config_json?.account?.display_name || "Epic account"}</div>
    <div className="break-all text-zinc-500">Account ID: {status?.account?.id || "Unknown"}</div>
    {isError ? <button className={button} onClick={() => refetch()}>Could not load Epic status. Retry</button> : <>
      <p>Authentication: {status?.authentication_status || "Loading"} · {c.is_paused ? "Paused" : c.is_disconnected ? "Disconnected" : "Enabled"}</p>
      <p>{status?.imported_games ?? 0} imported games · {status?.games_with_playtime ?? 0} with reported playtime · {status?.imported_playtime_seconds != null ? formatDurationFull(status.imported_playtime_seconds) : "Playtime unavailable"}</p>
      <p>Last sync: {formatDate(status?.last_sync_at)} · Next: {formatDate(status?.next_sync_at)}</p>
      {status?.job?.status === "running" && <p role="status" className="text-indigo-300">Synchronizing library… {status.job.items_processed} records committed so far.</p>}
    </>}
    {c.last_error && <p className="text-rose-300">{c.last_error}</p>}
    <div className="flex flex-wrap gap-2">
      <button disabled={busy} className={button} onClick={reauthenticate}>Reauthenticate</button>
      <button disabled={busy || c.is_disconnected} className={button} onClick={() => action(`/providers/${c.id}/test`)}>Test Connection</button>
      <button disabled={busy || c.is_disconnected || c.is_paused || status?.job?.status === "running"} className={button} onClick={() => action(`/providers/epic/${c.id}/sync`)}>Sync Now</button>
      <button disabled={busy || c.is_disconnected} className={button} onClick={() => action(`/providers/${c.id}`, { is_paused: !c.is_paused }, "PATCH")}>{c.is_paused ? "Resume" : "Pause"}</button>
      <button disabled={busy || c.is_disconnected} className={button} onClick={() => action(`/providers/${c.id}/disconnect`)}>Disconnect</button>
    </div>
    <label className="flex flex-wrap items-center gap-2">Automatic synchronization
      <select value={c.sync_interval_minutes} disabled={busy} className="rounded border border-zinc-700 bg-zinc-900 px-2 py-1" onChange={e => action(`/providers/${c.id}`, { sync_interval_minutes: Number(e.target.value) }, "PATCH")}>
        {[0, 60, 360, 720, 1440].map(minutes => <option key={minutes} value={minutes}>{minutes ? `Every ${minutes / 60} hours` : "Manual only"}</option>)}
      </select>
    </label>
    <div className="flex flex-wrap gap-3">{([['fetch_achievements', 'Achievements when supported', true], ['fetch_cloud_metadata', 'Cloud-save metadata only (no downloads)', false]] as const).map(([key, label, fallback]) =>
      <label key={key} className="flex items-center gap-2"><input type="checkbox" disabled={busy} checked={c.config_json?.[key] ?? fallback}
        onChange={e => action(`/providers/${c.id}`, { config_json: { [key]: e.target.checked } }, 'PATCH')} />{label}</label>
    )}</div>
    <details><summary className="cursor-pointer text-indigo-300">Capabilities, availability and recent diagnostics</summary>
      <dl className="mt-2 space-y-1">{Object.entries(status?.capabilities || {}).map(([name, value]) => <div key={name}><dt className="inline capitalize">{name.replace(/_/g, " ")}: </dt><dd className="inline text-zinc-500">{String(value)}</dd></div>)}</dl>
      {(status?.sync_details?.unavailable || []).length > 0 && <p className="mt-2 text-amber-300">Not returned on last sync: {status.sync_details.unavailable.join(", ")}</p>}
    </details>
  </div>;
};
