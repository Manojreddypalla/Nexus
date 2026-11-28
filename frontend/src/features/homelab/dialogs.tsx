import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Host, Data, intervals, pretty, request, when } from "./api";
import { apiFetch } from "../../lib/api";
import { Badge, Empty, ErrorNote, Field, Modal } from "./ui";

export function HostDialog({ host, close, saved }: { host?: Host; close: () => void; saved: () => void }) {
  const [form, setForm] = useState({ name: host?.name || "", hostname: host?.hostname || "", port: host?.port || 22, username: host?.username || "" });
  const [mode, setMode] = useState("password");
  const [password, setPassword] = useState("");
  const [privateKey, setPrivateKey] = useState("");
  const [passphrase, setPassphrase] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [fingerprint, setFingerprint] = useState(host?.host_key_fingerprint || "");
  const [verified, setVerified] = useState(Boolean(host));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<any>();
  function change(key: keyof typeof form, value: any) {
    setForm({ ...form, [key]: value });
    if (key === "hostname" || key === "port") { setFingerprint(""); setVerified(false); }
  }
  async function probe() {
    setBusy(true); setError(null);
    try { const r = await request("/host-key", { hostname: form.hostname, port: form.port }, "POST", 30000); setFingerprint(r.fingerprint); setVerified(false); }
    catch (e) { setError(e); }
    finally { setBusy(false); }
  }
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError(null);
    try {
      if (!verified) throw new Error("Verify the SSH fingerprint before saving this connection.");
      const secret = mode === "key" ? privateKey ? { private_key: privateKey, ...(passphrase ? { passphrase } : {}) } : {} : password ? { password } : {};
      await request(host ? `/hosts/${host.id}/connection` : "/hosts", { ...form, host_key_fingerprint: fingerprint, ...secret }, host ? "PUT" : "POST");
      saved(); close();
    } catch (e) { setError(e); }
    finally { setPassword(""); setPrivateKey(""); setPassphrase(""); setBusy(false); }
  }
  return <Modal title={host ? `Edit ${host.name}` : "Add SSH server"} onClose={close} busy={busy}><form className="hl-form" onSubmit={submit}>
    {error && <ErrorNote error={error} />}
    <Field label="Server name"><input className="hl-input" value={form.name} onChange={e => change("name", e.target.value)} required maxLength={120} placeholder="Home server" /></Field>
    <div className="hl-form-row"><Field label="Hostname or IP"><input className="hl-input" value={form.hostname} onChange={e => change("hostname", e.target.value)} required autoComplete="off" placeholder="192.168.1.96" /></Field><Field label="SSH port"><input className="hl-input" type="number" value={form.port} min={1} max={65535} onChange={e => change("port", Number(e.target.value))} required /></Field></div>
    <Field label="SSH username"><input className="hl-input" value={form.username} onChange={e => change("username", e.target.value)} autoComplete="off" required /></Field>
    <div className="hl-form-row"><Field label="Authentication"><select className="hl-input" value={mode} onChange={e => { setMode(e.target.value); setPassword(""); setPrivateKey(""); setPassphrase(""); }}><option value="password">Password</option><option value="key">Private key</option></select></Field><div className="flex items-end"><button type="button" className="hl-button w-full" disabled={busy || !form.hostname || !form.port} onClick={probe}>{busy ? "Checking…" : "Discover host fingerprint"}</button></div></div>
    {mode === "password" ? <Field label={host ? "New SSH password (optional)" : "SSH password"} help={host ? "Leave credentials blank to keep the stored authentication." : "Encrypted on the backend. Never saved in browser preferences."}><input className="hl-input" type="password" value={password} onChange={e => setPassword(e.target.value)} required={!host} autoComplete="new-password" /></Field> : <>
      <Field label={host ? "New private key (optional)" : "Private key"} help="Paste the complete private key. It stays encrypted on the backend."><textarea className="hl-input font-mono" rows={4} style={!showKey ? { WebkitTextSecurity: "disc" } as React.CSSProperties : {}} value={privateKey} onChange={e => setPrivateKey(e.target.value)} autoComplete="off" spellCheck={false} required={!host} /></Field>
      <label className="hl-check"><input type="checkbox" checked={showKey} onChange={e => setShowKey(e.target.checked)} />Show private key</label>
      <Field label="Key passphrase (if required)"><input className="hl-input" type="password" value={passphrase} onChange={e => setPassphrase(e.target.value)} autoComplete="new-password" /></Field>
    </>}
    <Field label="Trusted SHA256 fingerprint" help="Compare the discovered value with a trusted SSH client or the server console before accepting it."><input className="hl-input font-mono" value={fingerprint} onChange={e => { setFingerprint(e.target.value); setVerified(false); }} placeholder="SHA256:…" pattern="SHA256:[A-Za-z0-9+/]{43}" required /></Field>
    <label className="hl-check"><input type="checkbox" checked={verified} onChange={e => setVerified(e.target.checked)} required />I have verified this server’s fingerprint.</label>
    <div className="hl-notice">New servers start with read-only monitoring. Administration and terminal access are disabled.</div>
    <div className="hl-modal-actions"><button type="button" className="hl-button" disabled={busy} onClick={close}>Cancel</button><button className="hl-button hl-primary" disabled={busy || !verified}>{busy ? "Saving…" : "Save connection"}</button></div>
  </form></Modal>;
}

export function SettingsDialog({ host, close, saved }: { host: Host; close: () => void; saved: () => void }) {
  const config = host.config_json || {};
  const [settings, setSettings] = useState({ is_enabled: host.is_enabled, management_enabled: host.management_enabled, terminal_enabled: host.terminal_enabled });
  const [features, setFeatures] = useState<Data>({ ...config.features });
  const [poll, setPoll] = useState<Data>({ ...intervals, ...config.intervals });
  const [retention, setRetention] = useState(config.retention_days || 14);
  const [services, setServices] = useState((config.allowed_services || []).join("\n"));
  const [alerts, setAlerts] = useState(Boolean(config.alerts_enabled));
  const [temp, setTemp] = useState(config.temperature_limit_c ?? 80);
  const [free, setFree] = useState(config.storage_free_percent ?? 5);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<any>();
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError(null);
    try {
      await request(`/hosts/${host.id}`, { ...settings, current_password: password, config_json: { intervals: poll, features, retention_days: retention, allowed_services: services.split(/[\n,]/).map((x: string) => x.trim()).filter(Boolean), alerts_enabled: alerts, temperature_limit_c: temp, storage_free_percent: free } }, "PATCH");
      saved(); close();
    } catch (e) { setError(e); }
    finally { setPassword(""); setBusy(false); }
  }
  return <Modal title={`${host.name} · Monitoring & access`} onClose={close} busy={busy} wide><form onSubmit={submit} className="hl-form">
    {error && <ErrorNote error={error} />}
    <div className="hl-form-row"><div className="space-y-4">
      <h3 className="font-medium text-sm text-white">Connection & administration</h3>
      {([['is_enabled', 'Enable SSH monitoring'], ['management_enabled', 'Enable confirmed management actions'], ['terminal_enabled', 'Enable browser terminal']] as const).map(([key, label]) => <label key={key} className="hl-check"><input type="checkbox" checked={settings[key]} onChange={e => setSettings({ ...settings, [key]: e.target.checked })} />{label}</label>)}
      <div className="hl-notice">Configure a dedicated SSH key or replace the previously shared weak password before enabling administration. Nexus does not grant sudo permissions.</div>
      <Field label="Approved systemd services" help="One full unit name per line, for example smbd.service. Critical SSH, Docker, Tailscale and network services remain protected."><textarea className="hl-input font-mono" value={services} onChange={e => setServices(e.target.value)} rows={4} /></Field>
      <Field label="History retention (days)"><input className="hl-input" type="number" min={1} max={90} required value={retention} onChange={e => setRetention(Number(e.target.value))} /></Field>
    </div><div className="space-y-3"><h3 className="font-medium text-sm text-white">Collection intervals</h3><div className="text-xs text-zinc-500">Seconds between actual remote observations.</div>
      {Object.entries(intervals).map(([key, minimum]) => <div className="flex items-center gap-3" key={key}><label className="hl-check flex-1 capitalize"><input type="checkbox" checked={features[key] !== false} onChange={e => setFeatures({ ...features, [key]: e.target.checked })} />{key}</label><input aria-label={`${key} interval in seconds`} className="hl-input max-w-28" type="number" min={minimum} max={86400} value={poll[key]} onChange={e => setPoll({ ...poll, [key]: Number(e.target.value) })} required /><span className="text-xs text-zinc-500">sec</span></div>)}
    </div></div>
    <div className="hl-separator" /><label className="hl-check"><input type="checkbox" checked={alerts} onChange={e => setAlerts(e.target.checked)} />Show local alerts for reachability, unhealthy containers, temperature and free space</label>
    <div className="hl-form-row"><Field label="Temperature threshold (°C)"><input type="number" className="hl-input" min={30} max={120} value={temp} onChange={e => setTemp(Number(e.target.value))} required /></Field><Field label="Low storage threshold (% free)"><input type="number" className="hl-input" min={1} max={50} value={free} onChange={e => setFree(Number(e.target.value))} required /></Field></div>
    <Field label="Confirm your Nexus password" help="Required to change monitoring configuration or administration access."><input className="hl-input" type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required /></Field>
    <div className="hl-modal-actions"><button type="button" className="hl-button" disabled={busy} onClick={close}>Cancel</button><button className="hl-button hl-primary" disabled={busy}>{busy ? "Saving…" : "Save settings"}</button></div>
  </form></Modal>;
}

export interface PendingAction { kind: "container" | "compose" | "service"; target: string; name: string; action: string; members?: string[] }
export function ActionDialog({ host, action, close, changed, verified }: { host: Host; action: PendingAction; close: () => void; changed: () => void; verified: () => void }) {
  const [password, setPassword] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [phase, setPhase] = useState("");
  const [error, setError] = useState<any>();
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setError(null); setBusy(true);
    const body = { kind: action.kind, target: action.target, action: action.action };
    try {
      setPhase("Checking authorization…");
      const approval = await request(`/hosts/${host.id}/actions/approve`, { ...body, confirmed, current_password: password });
      setPassword(""); setPhase("Executing and verifying observed state…");
      const result = await request(`/hosts/${host.id}/actions/execute`, { ...body, approval: approval.approval }, "POST", Math.max(120000, (action.members?.length || 1) * 55000 + 65000));
      if (!result.verified) throw new Error("The operation was attempted, but the resulting state was not verified. Review the audit log and refresh the server.");
      verified();
      close();
    } catch (e) { setError(e); }
    finally { setPassword(""); setBusy(false); setPhase(""); changed(); }
  }
  return <Modal title={`Confirm ${action.action}`} onClose={close} busy={busy}><form onSubmit={submit} className="hl-form">
    {error && <ErrorNote error={error} />}
    <div className="hl-notice"><strong className="text-white capitalize">{action.action} {action.name}</strong><div>Server: {host.name} · {host.hostname}</div>{action.members && <div className="mt-2">Affects {action.members.length} existing containers: {action.members.join(", ")}</div>}</div>
    <label className="hl-check"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} required disabled={busy} />I confirm this operation on this server.</label>
    <Field label="Your Nexus account password"><input className="hl-input" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required disabled={busy} /></Field>
    <p className="text-xs text-zinc-500">The backend will check the resulting state and record the outcome in the audit log.</p>
    <div className="hl-modal-actions"><button type="button" className="hl-button" onClick={close} disabled={busy}>Cancel</button><button className="hl-button hl-danger" disabled={busy || !confirmed || !password}>{busy ? phase : `Confirm ${action.action}`}</button></div>
  </form></Modal>;
}

export function AuditDialog({ host, close }: { host: Host; close: () => void }) {
  const q = useQuery({ queryKey: ["homelab-audit", host.id], queryFn: () => apiFetch<Data[]>(`/homelab/hosts/${host.id}/audit`) });
  return <Modal title={`${host.name} · Management audit`} onClose={close} wide>{q.isPending ? <Empty title="Loading audit…" /> : q.isError ? <ErrorNote error={q.error} /> : !q.data?.length ? <Empty title="No management actions recorded" /> : <div className="space-y-3">{q.data.map((entry, i) => <div key={i} className="hl-notice"><div className="flex justify-between gap-3"><strong>{entry.action}</strong><Badge state={entry.result?.verified ? "verified" : entry.action === "terminal:open" ? "connected" : "unverified"} /></div><div className="hl-sub">{when(entry.at)} · {entry.target}</div><details className="mt-2"><summary className="cursor-pointer text-xs">Observed result</summary><pre className="hl-code mt-2">{pretty(entry.result)}</pre></details></div>)}</div>}</Modal>;
}
