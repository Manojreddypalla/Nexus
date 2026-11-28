import React, { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, FileText, Plus, RefreshCw, Server, Settings, ShieldCheck } from "lucide-react";
import { apiFetch } from "../../lib/api";
import { ago, Data, Host, list, Monitor, pretty, request, sections, Section, when } from "./api";
import { ActionDialog, AuditDialog, HostDialog, PendingAction, SettingsDialog } from "./dialogs";
import { Badge, Empty, ErrorNote, Modal, Panel } from "./ui";
import { ComposeView, DockerView, HistoryView, NetworkView, Overview, ServicesView, SMBView, StorageView, ViewProps } from "./resources";
import { MonitorsView } from "./monitors";
import { LogsView, TerminalView } from "./streams";
import "./homelab.css";

export const HomelabPage: React.FC = () => {
  const { section: rawSection } = useParams<{ section: string }>();
  const section = sections.find(x => x.id === rawSection)?.id || "overview";
  useEffect(() => { window.scrollTo({ top: 0 }); }, [section]);
  const info = sections.find(x => x.id === section)!;
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const qc = useQueryClient();
  const hosts = useQuery({ queryKey: ["homelab-hosts"], queryFn: () => apiFetch<Host[]>("/homelab/hosts"), refetchInterval: 30000 });
  const selected = (hosts.data || []).find(h => h.id === params.get("host")) || hosts.data?.[0];
  const snapshot = useQuery({ queryKey: ["homelab-snapshot", selected?.id], queryFn: () => apiFetch<{ host: Host; data: Data }>(`/homelab/hosts/${selected!.id}/snapshot`), enabled: Boolean(selected), refetchInterval: 30000 });
  const monitors = useQuery({ queryKey: ["homelab-monitors"], queryFn: () => apiFetch<Monitor[]>("/homelab/monitors"), refetchInterval: 60000 });
  const alerts = useQuery({ queryKey: ["homelab-alerts"], queryFn: () => apiFetch<Data[]>("/homelab/alerts"), refetchInterval: 60000 });
  const [connectionDialog, setConnectionDialog] = useState<Host | "new" | null>(null);
  const [settingsDialog, setSettingsDialog] = useState<Host | null>(null);
  const [audit, setAudit] = useState<Host | null>(null);
  const [action, setAction] = useState<PendingAction | null>(null);
  const [inspection, setInspection] = useState<{ title: string; value: any } | null>(null);
  const [toast, setToast] = useState<{ message: string; error: boolean } | null>(null);
  const [busy, setBusy] = useState("");
  function changed() { qc.invalidateQueries({ queryKey: ["homelab-hosts"] }); qc.invalidateQueries({ queryKey: ["homelab-snapshot"] }); qc.invalidateQueries({ queryKey: ["homelab-monitors"] }); qc.invalidateQueries({ queryKey: ["homelab-alerts"] }); qc.invalidateQueries({ queryKey: ["homelab-audit"] }); }
  async function run(id: string, operation: () => Promise<any>, success: string) {
    setBusy(id); setToast(null);
    try { await operation(); setToast({ message: success, error: false }); changed(); }
    catch (e: any) { setToast({ message: e.message || "The operation failed.", error: true }); }
    finally { setBusy(""); }
  }
  function refresh(host: Host) { return run(host.id, () => request(`/hosts/${host.id}/discover`), "Read-only discovery queued. The snapshot updates after collection finishes."); }
  function select(id: string) { setParams({ host: id }); }
  function openLogs(kind: string, target: string) { const next = new URLSearchParams({ host: selected!.id, kind, target }); navigate(`/homelab/logs?${next}`); }
  const data = snapshot.data?.data || {};
  const host = snapshot.data?.host && snapshot.data.host.id === selected?.id ? snapshot.data.host : selected;
  const props: ViewProps | null = host ? { host, data, action: setAction, inspect: (title, value) => setInspection({ title, value }), logs: openLogs } : null;
  function hostCard(h: Host, connection = false) {
    return <Panel key={h.id}><div className="hl-pad space-y-4"><div className="flex justify-between gap-3"><div className="flex gap-3"><div className="rounded-xl bg-zinc-800/70 p-3 h-fit"><Server size={20} className="text-indigo-300" /></div><div><button className="text-left text-sm font-semibold text-zinc-100" onClick={() => { select(h.id); if (section === "servers") navigate(`/homelab/overview?host=${h.id}`); }}>{h.name}</button><div className="hl-sub">{h.username}@{h.hostname}:{h.port}</div></div></div><Badge state={!h.is_enabled ? "disconnected" : h.status} /></div>
      {h.last_error && <div className="text-xs text-amber-200">{h.last_error}</div>}
      <div className="hl-kv"><dt>Last successful connection</dt><dd>{when(h.last_success_at)}</dd><dt>Access</dt><dd>{h.management_enabled ? "Confirmed administration" : "Read-only monitoring"}</dd></div>
      {connection && <div className="text-[10px] text-zinc-500 break-all font-mono"><span className="text-zinc-400">Trusted key:</span> {h.host_key_fingerprint}</div>}
      <div className="hl-toolbar"><button className="hl-button" onClick={() => setConnectionDialog(h)}>Edit connection</button><button className="hl-button" onClick={() => setSettingsDialog(h)}>Settings</button>{h.is_enabled ? <><button className="hl-button" disabled={Boolean(busy)} onClick={() => refresh(h)}>Test / discover</button><button className="hl-button" disabled={Boolean(busy)} onClick={() => run(h.id, () => request(`/hosts/${h.id}/disconnect`), "Monitoring disconnected. Remote services were not changed.")}>Disconnect</button></> : <button className="hl-button" disabled={Boolean(busy)} onClick={() => run(h.id, () => request(`/hosts/${h.id}`, { is_enabled: true }, "PATCH"), "Monitoring enabled. Discovery will run in the background.")}>Reconnect</button>}</div>
    </div></Panel>;
  }
  return <div className="homelab">
    <header className="hl-header"><div><div className="hl-eyebrow flex items-center gap-2"><Server size={12} /> Home Server</div><h1 className="hl-title">{info.title}</h1><p className="hl-description">{info.description}</p></div><div className="hl-toolbar"><button className="hl-button" onClick={() => setConnectionDialog("new")}><Plus size={14} />Add server</button>{host && <button className="hl-button" disabled={Boolean(busy) || !host.is_enabled} onClick={() => refresh(host)}><RefreshCw size={14} className={busy === host.id ? "animate-spin" : ""} />{busy === host.id ? "Queuing…" : "Refresh discovery"}</button>}</div></header>
    <nav className="mb-4 lg:hidden" aria-label="Home Server pages"><select className="hl-input" aria-label="Home Server page" value={section} onChange={e => navigate(`/homelab/${e.target.value}${selected ? `?host=${selected.id}` : ""}`)}>{sections.map(page => <option key={page.id} value={page.id}>{page.title}</option>)}</select></nav>
    {toast && <div role={toast.error ? "alert" : "status"} className={`hl-notice mb-5 flex items-start justify-between gap-4 ${toast.error ? "text-rose-200 border-rose-900" : "hl-success"}`}><span>{toast.message}</span><button className="text-xs" aria-label="Dismiss message" onClick={() => setToast(null)}>Dismiss</button></div>}
    {hosts.isError && <ErrorNote error={hosts.error} />}
    {host && <div className="hl-host-strip"><div className="hl-toolbar"><select aria-label="Selected server" className="hl-input hl-select min-w-40" value={host.id} onChange={e => select(e.target.value)}>{hosts.data?.map(h => <option key={h.id} value={h.id}>{h.name}</option>)}</select><Badge state={!host.is_enabled ? "disconnected" : host.status} /><span className="text-xs text-zinc-500" title={when(host.last_success_at)}>Last connected {ago(host.last_success_at)}</span></div><div className="hl-toolbar"><span className="text-xs text-zinc-500 flex items-center gap-1.5"><ShieldCheck size={13} />{host.management_enabled ? "Confirmed administration" : "Read only"}</span><button className="hl-icon-button" aria-label="Server monitoring settings" title="Server monitoring settings" onClick={() => setSettingsDialog(host)}><Settings size={15} /></button><button className="hl-icon-button" aria-label="Management audit" title="Management audit" onClick={() => setAudit(host)}><FileText size={15} /></button></div></div>}
    {host?.last_error && <div className="hl-notice mb-5 text-amber-200">{host.last_error} Cached observations retain their original timestamps.</div>}
    {hosts.isPending ? <Panel><Empty title="Loading connected servers…" /></Panel> : <>
      {section === "servers" ? <div className="space-y-6"><div className="hl-card-list">{hosts.data?.map(h => hostCard(h))}</div>{!hosts.data?.length && !hosts.isError && <Panel><Empty title="No servers configured">Add your first SSH connection to discover its existing infrastructure.</Empty></Panel>}<MonitorsView hosts={hosts.data || []} monitors={monitors.data || []} error={monitors.error} changed={changed} /><Panel><div className="hl-pad flex flex-wrap justify-between items-center gap-3"><div><h2 className="text-sm text-zinc-200">Saved service shortcuts</h2><p className="hl-sub">Your existing provider health checks and custom web links.</p></div><Link className="hl-button" to="/system/servers/shortcuts">Open saved shortcuts <ArrowUpRight size={14} /></Link></div></Panel></div> : section === "ssh" ? <div className="space-y-6"><div className="hl-card-list">{hosts.data?.map(h => hostCard(h, true))}</div>{host ? <TerminalView key={host.id} host={host} /> : <Panel><Empty title="Add a trusted SSH connection">Credentials remain encrypted on the backend.</Empty></Panel>}</div> : !host ? !hosts.isError && <Panel><Empty title="Connect your first home server"><p>Add an SSH connection to start collecting real infrastructure data.</p><button className="hl-button hl-primary mt-4" onClick={() => setConnectionDialog("new")}>Add SSH server <ArrowUpRight size={14} /></button></Empty></Panel> : snapshot.isPending ? <Panel><Empty title="Loading server snapshot…" /></Panel> : snapshot.isError ? <ErrorNote error={snapshot.error} /> : <>
        {section === "overview" && <><Overview host={host} data={data} monitors={(monitors.data || []).filter(m => !m.host_id || m.host_id === host.id)} monitorsLoading={monitors.isPending} alerts={(alerts.data || []).filter(a => a.host_id === host.id)} />{monitors.isError && <ErrorNote error={monitors.error} />}{alerts.isError && <ErrorNote error={alerts.error} />}</>}
        {section === "containers" && props && <DockerView {...props} />}
        {section === "compose" && props && <ComposeView {...props} />}
        {section === "services" && props && <ServicesView {...props} />}
        {section === "storage" && props && <StorageView {...props} />}
        {section === "network" && props && <NetworkView {...props} />}
        {section === "smb" && props && <SMBView {...props} />}
        {section === "history" && <HistoryView host={host} data={data} />}
        {section === "logs" && <LogsView key={`${host.id}:${params.get("kind")}:${params.get("target")}`} host={host} data={data} initial={{ kind: params.get("kind") || "container", target: params.get("target") || "" }} />}
      </>}
    </>}
    <footer className="mt-6 text-[10px] text-zinc-600">Read-only collection refreshes every 30 seconds in this view. Individual backend collection intervals and timestamps apply.</footer>
    {connectionDialog && <HostDialog host={connectionDialog === "new" ? undefined : connectionDialog} close={() => setConnectionDialog(null)} saved={changed} />}
    {settingsDialog && <SettingsDialog host={settingsDialog} close={() => setSettingsDialog(null)} saved={changed} />}
    {action && host && <ActionDialog host={host} action={action} close={() => setAction(null)} changed={changed} verified={() => setToast({ message: `${action.name}: ${action.action} verified from a new server observation.`, error: false })} />}
    {audit && <AuditDialog host={audit} close={() => setAudit(null)} />}
    {inspection && <Modal title={inspection.title} onClose={() => setInspection(null)} wide><pre className="hl-code">{pretty(inspection.value)}</pre></Modal>}
  </div>;
};
