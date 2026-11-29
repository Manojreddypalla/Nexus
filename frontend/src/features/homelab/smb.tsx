import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../lib/api";
import { Host, request } from "./api";
import { Empty, ErrorNote, Field, Modal, Panel } from "./ui";

type Share = { name: string; path: string; username: string; read_only: boolean };
type Plan = { share: Share; configuration_hash: string };

export function SMBShareManager({ host }: { host: Host }) {
  const [open, setOpen] = useState(false);
  const [spec, setSpec] = useState<Share>({ name: "", path: "", username: "", read_only: true });
  const [plan, setPlan] = useState<Plan | null>(null);
  const [password, setPassword] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<any>();
  const [saved, setSaved] = useState<Share | null>(null);
  const client = useQueryClient();
  const options = useQuery({
    queryKey: ["homelab-smb-options", host.id],
    queryFn: () => apiFetch<{ mounts: { target: string; source: string; fstype: string }[]; users: string[] }>(`/homelab/hosts/${host.id}/smb/options`, {}, 60000),
    enabled: open && host.management_enabled,
    retry: false,
  });
  function close() { if (!busy) { setOpen(false); setPlan(null); setPassword(""); setError(null); setConfirmed(false); } }
  async function preview(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setError(null);
    try {
      setPlan(await request<Plan>(`/hosts/${host.id}/smb/preview`, { ...spec, name: spec.name.trim(), path: spec.path.trim() }, "POST", 60000));
    } catch (error) { setError(error); }
    finally { setBusy(false); }
  }
  async function create(event: React.FormEvent) {
    event.preventDefault(); if (!plan) return;
    setBusy(true); setError(null);
    try {
      const body = { ...plan.share, configuration_hash: plan.configuration_hash };
      const ticket = await request<{ approval: string }>(`/hosts/${host.id}/smb/approve`, { ...body, confirmed, current_password: password }, "POST", 60000);
      setPassword("");
      await request(`/hosts/${host.id}/smb/execute`, { ...body, approval: ticket.approval }, "POST", 120000);
      setSaved(plan.share); setOpen(false); setPlan(null); setConfirmed(false);
      void client.invalidateQueries({ queryKey: ["homelab-snapshot"] });
      void client.invalidateQueries({ queryKey: ["homelab-audit"] });
      void client.invalidateQueries({ queryKey: ["homelab-smb-options", host.id] });
    } catch (error) { setError(error); }
    finally { setBusy(false); setPassword(""); }
  }
  return <>
    <Panel title="Share storage with other devices"><div className="hl-pad space-y-3">
      <p className="text-sm text-zinc-400">Share a mounted drive or a folder on it using an existing Samba account.</p>
      <button type="button" className="hl-button hl-primary" disabled={!host.management_enabled || !host.is_enabled || host.status !== "online"} onClick={() => { setSpec({ name: "", path: "", username: "", read_only: true }); setSaved(null); setOpen(true); }}>Share a drive or folder</button>
      {!host.management_enabled && <p className="text-xs text-zinc-500">Enable server management in this server’s settings to add shares.</p>}
      {saved && <div role="status" className="hl-notice">Share saved and Samba configuration reloaded. Connect to <strong>{`\\\\${host.hostname}\\${saved.name}`}</strong> using the Samba account <strong>{saved.username}</strong>. {saved.read_only ? "Read-only access." : "Read/write access."}</div>}
    </div></Panel>
    {open && <Modal title="Share storage" onClose={close} busy={busy}>
      {error && <ErrorNote error={error} />}
      {options.isPending ? <Empty title={options.fetchStatus === "paused" || !navigator.onLine ? "Reconnect to load mounted drives and Samba accounts" : "Checking mounted drives and Samba accounts…"} /> : options.isError ? <ErrorNote error={options.error} /> : !plan ? <form onSubmit={preview} className="hl-form">
        <Field label="Share name"><input className="hl-input" value={spec.name} maxLength={64} onChange={event => setSpec({ ...spec, name: event.target.value })} required disabled={busy} /></Field>
        <Field label="Mounted drive"><select aria-label="Mounted drive" className="hl-input" value={options.data?.mounts.some(mount => mount.target === spec.path) ? spec.path : ""} onChange={event => setSpec({ ...spec, path: event.target.value })} disabled={busy}><option value="">Choose a drive, or enter a folder below</option>{options.data?.mounts.map(mount => <option key={mount.target} value={mount.target}>{mount.target} · {mount.source}</option>)}</select></Field>
        <Field label="Drive or folder path"><input className="hl-input font-mono" value={spec.path} onChange={event => setSpec({ ...spec, path: event.target.value })} placeholder="/media/your-drive/folder" required disabled={busy} /></Field>
        <Field label="Samba account"><select aria-label="Samba account" className="hl-input" value={spec.username} onChange={event => setSpec({ ...spec, username: event.target.value })} required disabled={busy}><option value="">Choose an account</option>{options.data?.users.map(user => <option key={user}>{user}</option>)}</select></Field>
        {!options.data?.users.length && <p className="text-xs text-amber-300">Create a Samba account on the server before adding a share.</p>}
        <label className="hl-check"><input type="checkbox" checked={!spec.read_only} onChange={event => setSpec({ ...spec, read_only: !event.target.checked })} disabled={busy} />Allow changes from other devices</label>
        <div className="hl-modal-actions"><button type="button" className="hl-button" onClick={close} disabled={busy}>Cancel</button><button className="hl-button hl-primary" disabled={busy || !spec.username}>{busy ? "Checking…" : "Review share"}</button></div>
      </form> : <form onSubmit={create} className="hl-form">
        <div className="hl-notice"><strong>{plan.share.name}</strong><div>Server: {host.name}</div><div className="break-all">Directory: {plan.share.path}</div><div>Samba account: {plan.share.username}</div><div>{plan.share.read_only ? "Read-only" : "Read/write"} · authenticated access</div></div>
        <label className="hl-check"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} required disabled={busy} />I confirm this directory and its access permissions.</label>
        <Field label="Your Nexus account password"><input className="hl-input" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} required disabled={busy} /></Field>
        <p className="text-xs text-zinc-500">Existing shares are preserved. The server validates and backs up its Samba configuration before applying this share.</p>
        <div className="hl-modal-actions"><button type="button" className="hl-button" onClick={() => { setPlan(null); setPassword(""); setConfirmed(false); }} disabled={busy}>Edit</button><button className="hl-button hl-primary" disabled={busy || !confirmed || !password}>{busy ? "Saving and verifying…" : "Create share"}</button></div>
      </form>}
    </Modal>}
  </>;
}
