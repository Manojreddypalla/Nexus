import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ExternalLink, FileText, Search, ShieldCheck } from "lucide-react";
import { apiFetch } from "../../lib/api";
import { ago, bytes, containerLink, Data, Host, instant, list, percent, pretty, protectedServices, ratio, shortDuration, when } from "./api";
import { Badge, Empty, ErrorNote, JsonDetails, Meter, Panel, Stat, Timestamp, Unavailable } from "./ui";
import { PendingAction } from "./dialogs";
import { SMBShareManager } from "./smb";

export interface ViewProps { host: Host; data: Data; action: (value: PendingAction) => void; inspect: (title: string, value: any) => void; logs: (kind: string, target: string) => void }
export function HistoryChart({ host, category = "hardware", hours = 6 }: { host: Host; category?: string; hours?: number }) {
  const q = useQuery({ queryKey: ["homelab-history", host.id, category, hours], queryFn: () => apiFetch<Data[]>(`/homelab/hosts/${host.id}/history?category=${category}&hours=${hours}`), refetchInterval: 60000 });
  if (q.isPending) return <Empty title="Loading observations…" />;
  if (q.isError) return <ErrorNote error={q.error} />;
  if (!q.data?.length) return <Empty title="No observations in this range">Charts appear after successful monitoring checks.</Empty>;
  const rows: Data[] = [];
  let previous = 0;
  const interval = host.config_json?.intervals?.[category] || (category === "storage" ? 300 : 30);
  for (const sample of q.data) {
    const at = instant(sample.observed_at);
    if (previous && at - previous > interval * 2500) rows.push({ at: previous + interval * 1000, cpu: null, memory: null, rx: null, tx: null });
    const d = sample.data || {};
    const rates = Object.entries(d.rates || {}).filter(([name]) => !/^(lo|veth|docker|br-)/.test(name)).map(([, value]) => value as Data);
    rows.push({ at, cpu: typeof d.cpu_percent === "number" ? d.cpu_percent : null, memory: ratio(d.memory_used_bytes, d.memory_total_bytes), rx: rates.length ? rates.reduce((n, x) => n + (x.rx_bytes_per_second ?? 0), 0) : null, tx: rates.length ? rates.reduce((n, x) => n + (x.tx_bytes_per_second ?? 0), 0) : null });
    previous = at;
  }
  if (!rows.some(x => category === "hardware" ? x.cpu != null || x.memory != null : x.rx != null || x.tx != null)) return <Empty title="No numeric measurements in this category">Use the observation table to inspect the available data.</Empty>;
  return <div className="hl-pad"><div className="flex gap-5 text-xs text-zinc-400 mb-4"><span><span className="text-indigo-400">●</span> {category === "hardware" ? "CPU" : "Receive"}</span><span><span className="text-emerald-400">●</span> {category === "hardware" ? "Memory" : "Transmit"}</span><span className="ml-auto text-zinc-600">{q.data.length.toLocaleString()} observations</span></div>
    <div className="h-60 min-w-0"><ResponsiveContainer width="100%" height="100%"><LineChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
      <CartesianGrid stroke="#23232a" vertical={false} strokeDasharray="3 4" /><XAxis dataKey="at" type="number" domain={['dataMin', 'dataMax']} tickFormatter={n => new Date(n).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} stroke="#52525b" fontSize={10} minTickGap={45} tickLine={false} axisLine={false} />
      <YAxis domain={category === "hardware" ? [0, 100] : [0, "auto"]} tickFormatter={n => category === "hardware" ? `${n}%` : bytes(n)} width={62} stroke="#52525b" fontSize={10} tickLine={false} axisLine={false} />
      <Tooltip contentStyle={{ background: "#18181e", border: "1px solid #3f3f46", borderRadius: 8, fontSize: 12 }} labelFormatter={n => new Date(Number(n)).toLocaleString()} formatter={(value: any, name: any) => [category === "hardware" ? percent(value) : `${bytes(value)}/s`, name]} />
      <Line type="monotone" dataKey={category === "hardware" ? "cpu" : "rx"} name={category === "hardware" ? "CPU" : "Receive"} stroke="#a5b4fc" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls={false} />
      <Line type="monotone" dataKey={category === "hardware" ? "memory" : "tx"} name={category === "hardware" ? "Memory" : "Transmit"} stroke="#34d399" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls={false} />
    </LineChart></ResponsiveContainer></div><p className="mt-3 text-[10px] text-zinc-600">Missing measurements are gaps. Latest 2,000 samples at most; timestamps use your browser’s timezone.</p></div>;
}

export function Overview({ host, data, monitors, alerts, monitorsLoading }: { host: Host; data: Data; monitors: Data[]; alerts: Data[]; monitorsLoading: boolean }) {
  const h = data.hardware || {};
  const containers = list(data.docker?.containers);
  const mounts = list(data.storage?.mounts).filter(x => x.total_bytes > 0 && String(x.source).startsWith("/dev/"));
  return <div className="space-y-5"><Unavailable data={data.hardware} /><div className="hl-stats">
    <Stat label="CPU usage" value={percent(h.cpu_percent)} usage={typeof h.cpu_percent === "number" ? h.cpu_percent : null} detail={h.cpu_model || "CPU model unavailable"} />
    <Stat label="Memory" value={h.memory_total_bytes != null ? `${bytes(h.memory_used_bytes)} / ${bytes(h.memory_total_bytes)}` : "Unavailable"} usage={ratio(h.memory_used_bytes, h.memory_total_bytes)} detail={`Swap: ${bytes(h.swap_used_bytes)} / ${bytes(h.swap_total_bytes)}`} />
    <Stat label="Docker workloads" value={data.docker?.unavailable || !data.docker ? "Unavailable" : `${containers.filter(x => x.state === "running").length} / ${containers.length}`} detail={`${containers.filter(x => x.health === "unhealthy").length} reported unhealthy · ${list(data.docker?.compose).length} Compose projects`} />
    <Stat label="System uptime" value={shortDuration(h.uptime_seconds)} detail={`Temperature: ${typeof h.temperature_c === "number" ? `${h.temperature_c.toFixed(1)} °C` : "Unavailable"}`} />
  </div><div className="hl-grid"><Panel title="CPU & memory · Last 6 hours" extra={<Timestamp data={data} category="hardware" />}><HistoryChart host={host} /></Panel><Panel title="Host details"><div className="hl-pad"><dl className="hl-kv">
    <dt>Hostname</dt><dd>{h.hostname || "Not reported"}</dd><dt>Operating system</dt><dd>{h.os || "Not reported"}</dd><dt>Architecture</dt><dd>{h.architecture || "Unknown"}{h.cpu_count != null && ` · ${h.cpu_count} logical CPUs`}</dd><dt>Load average</dt><dd>{Array.isArray(h.load) ? h.load.map((n: number) => n.toFixed(2)).join(" / ") : "Unavailable"}</dd><dt>Last connected</dt><dd>{when(host.last_success_at)}</dd><dt>Access</dt><dd>{host.management_enabled ? "Confirmed administration" : "Read-only monitoring"}</dd><dt>Tailscale</dt><dd><Badge state={data.network?.tailscale?.state} /><div className="hl-sub">{list(data.network?.tailscale?.ips).length ? data.network.tailscale.ips.join(", ") : (data.network?.tailscale?.ips || []).join(", ") || "No address reported"}</div></dd>
  </dl></div></Panel></div>
    <div className="hl-grid"><Panel title="Storage utilization" extra={<Link className="hl-link text-xs" to={`/homelab/storage?host=${host.id}`}>All storage →</Link>}><div className="hl-pad space-y-5">{mounts.length ? mounts.map((x, i) => <div key={i}><div className="flex justify-between text-xs mb-2"><span className="text-zinc-300">{x.target}</span><span className="text-zinc-500">{bytes(x.free_bytes)} free</span></div><Meter value={ratio(x.used_bytes, x.total_bytes)} /><div className="hl-sub">{x.source} · {bytes(x.used_bytes)} of {bytes(x.total_bytes)}</div></div>) : <Empty title="No disk utilization reported" />}</div></Panel>
    <Panel title="Application availability" extra={<Link className="hl-link text-xs" to={`/homelab/servers?host=${host.id}`}>Manage checks →</Link>}><div className="divide-y divide-zinc-800/70">{monitorsLoading ? <Empty title="Loading availability checks…" /> : monitors.length ? monitors.map(m => <div className="px-5 py-3 flex justify-between items-center gap-3" key={m.id}><div><div className="text-xs text-zinc-200">{m.name}</div><div className="hl-sub">{m.latency_ms != null ? `${m.latency_ms} ms` : "Latency unknown"} · {ago(m.last_checked_at)}</div></div><Badge state={!m.is_enabled ? "monitoring paused" : m.status} /></div>) : <Empty title="No availability checks configured" />}</div></Panel></div>
    {alerts.length > 0 && <Panel title="Local alerts"><div className="hl-pad space-y-2">{alerts.map((alert, i) => <div key={i} className="hl-notice flex justify-between gap-4"><span>{alert.message}</span><Badge state={alert.severity} /></div>)}</div></Panel>}
  </div>;
}

export function DockerView({ host, data, action, inspect, logs }: ViewProps) {
  const [tab, setTab] = useState("containers");
  const [search, setSearch] = useState("");
  const [state, setState] = useState("");
  const docker = data.docker || {};
  const all = list(docker.containers);
  const rows = all.filter(x => `${x.name} ${x.image} ${x.compose_project || ""}`.toLowerCase().includes(search.toLowerCase()) && (!state || (state === "unhealthy" ? x.health === "unhealthy" : x.state === state)));
  return <><Unavailable data={docker} /><div className="hl-tabs" role="tablist" aria-label="Docker inventory">{["containers", "images", "volumes", "networks"].map(t => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className="capitalize">{t} <span className="ml-1 text-zinc-600">{list(docker[t]).length}</span></button>)}</div>
    {tab === "containers" ? <Panel title="Containers" extra={<Timestamp data={data} category="docker" />}><div className="hl-pad flex gap-3"><div className="relative flex-1"><Search size={14} className="absolute left-3 top-2.5 text-zinc-500" /><input aria-label="Search containers" className="hl-input pl-9" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search name, image or project…" /></div><select aria-label="Container state" className="hl-input hl-select" value={state} onChange={e => setState(e.target.value)}>{["", "running", "exited", "paused", "unhealthy"].map(s => <option value={s} key={s}>{s || "All states"}</option>)}</select></div>
      {!rows.length ? <Empty title={all.length ? "No containers match these filters" : "No containers reported"} /> : <div className="hl-table-wrap"><table className="hl-table"><thead><tr><th>Container / image</th><th>State</th><th>Resources</th><th>Ports / project</th><th>Controls</th></tr></thead><tbody>{rows.map(c => {
        const link = containerLink(host, c);
        return <tr key={c.id}><td><button className="hl-link text-left" onClick={() => inspect(c.name, c)}><strong>{c.name}</strong></button><div className="hl-sub max-w-64">{c.image}</div><div className="hl-sub">Started {c.started_at ? when(c.started_at) : "unknown"} · Restarts: {c.restart_count ?? "unknown"}</div></td><td><Badge state={c.state} /><div className="hl-sub">Health: {c.health || (docker.inspection?.available ? "No check" : "Unknown")}</div></td><td><div>CPU {c.stats?.CPUPerc ?? "Unknown"}</div><div className="hl-sub">RAM {c.stats?.MemUsage ?? "Unknown"}</div></td><td><div className="max-w-48 break-words text-[11px]">{c.ports || "No published ports"}</div><div className="hl-sub">{c.compose_project || "No Compose project"}</div></td><td><div className="hl-toolbar"><button className="hl-icon-button" aria-label={`View ${c.name} logs`} title="View logs" onClick={() => logs("container", c.id)}><FileText size={14} /></button>{link && <a className="hl-icon-button" aria-label={`Open ${c.name}`} title="Open web interface" href={link} target="_blank" rel="noreferrer"><ExternalLink size={14} /></a>}<select className="hl-input hl-select" aria-label={`Manage ${c.name}`} value="" disabled={!host.management_enabled || !host.is_enabled || host.status !== "online"} title={!host.management_enabled ? "Enable management in server settings" : "Confirmed actions"} onChange={e => { if (e.target.value) action({ kind: "container", target: c.id, name: c.name, action: e.target.value }); }}><option value="">Actions…</option>{(c.state === "running" ? ["stop", "restart", "pause"] : c.state === "paused" ? ["unpause", "stop"] : ["start"]).map(a => <option key={a} value={a}>{a === "unpause" ? "Resume" : a[0].toUpperCase() + a.slice(1)}</option>)}</select></div></td></tr>;
      })}</tbody></table></div>}</Panel> : <Panel title={`Docker ${tab}`} extra={<Timestamp data={data} category="docker" />}><Unavailable data={docker[tab]} />{!list(docker[tab]).length ? <Empty title={`No ${tab} reported`} /> : <div className="hl-table-wrap"><table className="hl-table"><thead><tr>{(tab === "images" ? ["Image", "Tag", "Size", "Created"] : tab === "volumes" ? ["Name", "Driver", "Scope", "Inspect"] : ["Name", "Driver", "Scope", "Inspect"]).map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{list(docker[tab]).map((row, i) => <tr key={i}><td><strong>{row.Repository || row.Name || row.ID || "Unknown"}</strong></td><td>{row.Tag || row.Driver || "—"}</td><td>{row.Size || row.Scope || "—"}</td><td>{tab === "images" ? row.CreatedSince || row.CreatedAt || "Unknown" : <button className="hl-link" onClick={() => inspect(row.Name || tab, row)}>Details</button>}</td></tr>)}</tbody></table></div>}</Panel>}
  </>;
}

export function ComposeView({ host, data, action, inspect, logs }: ViewProps) {
  const stacks = list(data.docker?.compose);
  const containers = list(data.docker?.containers);
  return <><div className="mb-4"><Timestamp data={data} category="docker" /></div><Unavailable data={data.docker?.compose} />{!stacks.length ? <Panel><Empty title="No Compose projects reported" /></Panel> : <div className="hl-card-list">{stacks.map(stack => {
    const name = stack.Name || stack.name;
    const members = containers.filter(c => c.compose_project === name);
    return <Panel key={name} title={name} extra={<Badge state={members.length && members.every(c => c.state === "running") ? "running" : "mixed"} />}><div className="hl-pad space-y-4"><div className="text-xs text-zinc-500">{stack.Status || "Status not reported"}</div><div className="space-y-2">{members.map(c => <div className="flex items-center justify-between gap-3 text-xs" key={c.id}><button className="hl-link" onClick={() => inspect(c.name, c)}>{c.name}</button><button title="View logs" onClick={() => logs("container", c.id)}><Badge state={c.state} /></button></div>)}{!members.length && <div className="hl-notice">Container membership unavailable. Stack controls are disabled.</div>}</div><div className="hl-sub">{stack.ConfigFiles || "Compose file path not reported"}</div><div className="hl-toolbar">{["start", "stop", "restart"].map(a => <button className="hl-button capitalize" key={a} disabled={!host.management_enabled || host.status !== "online" || !host.is_enabled || !members.length} onClick={() => action({ kind: "compose", target: name, name, action: a, members: members.map(c => c.name) })}>{a}</button>)}</div></div></Panel>;
  })}</div>}<p className="mt-4 text-xs text-zinc-500">Controls operate on existing project containers. Compose files, images and volumes are not modified or deleted.</p></>;
}

export function ServicesView({ host, data, action, logs }: ViewProps) {
  const [search, setSearch] = useState("");
  const [state, setState] = useState("");
  const rows = list(data.services?.services).filter(s => `${s.name} ${s.description}`.toLowerCase().includes(search.toLowerCase()) && (!state || s.active === state));
  return <Panel title="Systemd services" extra={<Timestamp data={data} category="services" />}><Unavailable data={data.services} /><div className="hl-pad flex gap-3"><input aria-label="Search system services" className="hl-input" placeholder="Search services…" value={search} onChange={e => setSearch(e.target.value)} /><select aria-label="Service state" className="hl-input hl-select" value={state} onChange={e => setState(e.target.value)}>{["", "active", "inactive", "failed"].map(s => <option key={s} value={s}>{s || "All states"}</option>)}</select></div>{!rows.length ? <Empty title="No matching services" /> : <div className="hl-table-wrap"><table className="hl-table"><thead><tr><th>Unit</th><th>Status</th><th>Access</th><th>Controls</th></tr></thead><tbody>{rows.map(s => {
    const critical = protectedServices.has(s.name);
    const allowed = !critical && (host.config_json?.allowed_services || []).includes(s.name);
    return <tr key={s.name}><td><strong>{s.name}</strong><div className="hl-sub max-w-lg">{s.description}</div></td><td><Badge state={s.active} /><div className="hl-sub">{s.state} · {s.load}</div></td><td>{critical ? <span className="inline-flex items-center gap-1 text-xs"><ShieldCheck size={13} />Protected</span> : allowed ? "Allowlisted" : "Read only"}</td><td><div className="hl-toolbar"><button className="hl-button" onClick={() => logs("service", s.name)}>Logs</button><select aria-label={`Manage ${s.name}`} className="hl-input hl-select" value="" disabled={!allowed || !host.management_enabled || host.status !== "online" || !host.is_enabled} onChange={e => { if (e.target.value) action({ kind: "service", target: s.name, name: s.name, action: e.target.value }); }}><option value="">Actions…</option>{["start", "stop", "restart"].map(a => <option key={a} value={a}>{a}</option>)}</select></div></td></tr>;
  })}</tbody></table></div>}</Panel>;
}

export function StorageView({ data, inspect }: ViewProps) {
  const [virtual, setVirtual] = useState(false);
  const storage = data.storage || {};
  const mounts = list(storage.mounts).filter(x => virtual || x.total_bytes > 0);
  return <div className="space-y-5"><Unavailable data={storage} /><Panel title="Mounted filesystems" extra={<Timestamp data={data} category="storage" />}><div className="hl-pad"><label className="hl-check"><input type="checkbox" checked={virtual} onChange={e => setVirtual(e.target.checked)} />Include virtual and permission-limited mounts</label></div>{!mounts.length ? <Empty title="No mounted filesystem measurements" /> : <div className="hl-table-wrap"><table className="hl-table"><thead><tr><th>Mount / device</th><th>Filesystem</th><th>Usage</th><th>Free / capacity</th></tr></thead><tbody>{mounts.map((m, i) => <tr key={i}><td><strong>{m.target}</strong><div className="hl-sub">{m.source || "Device not reported"}</div></td><td>{m.fstype || "Unknown"}</td><td className="min-w-40">{m.unavailable ? "Unavailable" : <><div className="mb-2">{percent(ratio(m.used_bytes, m.total_bytes))} · {bytes(m.used_bytes)} used</div><Meter value={ratio(m.used_bytes, m.total_bytes)} /></>}</td><td>{bytes(m.free_bytes)} / {bytes(m.total_bytes)}</td></tr>)}</tbody></table></div>}</Panel>
    <Panel title="Storage devices"><Unavailable data={storage.devices} />{list(storage.devices?.blockdevices).length ? <div className="hl-table-wrap"><table className="hl-table"><thead><tr><th>Device</th><th>Model</th><th>Capacity</th><th>Partitions</th></tr></thead><tbody>{list(storage.devices?.blockdevices).map(d => <tr key={d.name}><td><button className="hl-link" onClick={() => inspect(`/dev/${d.name}`, d)}>/dev/{d.name}</button></td><td>{d.model || "Unknown"}</td><td>{bytes(typeof d.size === "string" ? Number(d.size) : d.size)}</td><td>{list(d.children).map(c => c.name).join(", ") || d.type}</td></tr>)}</tbody></table></div> : <Empty title="Device inventory unavailable" />}</Panel>
    <Panel title="Drive health" extra={<Timestamp data={data} category="health" />}><div className="hl-pad space-y-3">{list(data.health?.disks).map(d => <div key={d.device} className="flex justify-between items-center gap-4 text-xs"><span>/dev/{d.device}</span><span>Temperature: {typeof d.temperature?.current === "number" ? `${d.temperature.current} °C` : "Not reported"}</span><Badge state={typeof d.smart_status?.passed === "boolean" ? d.smart_status.passed ? "healthy" : "failed" : "unavailable"} /></div>)}{!list(data.health?.disks).length && <Empty title="SMART data not reported" />}<p className="text-xs text-zinc-500">SMART and temperature require host support and read permissions. Missing health data is unknown.</p></div></Panel>
  </div>;
}

export function NetworkView({ host, data, inspect }: ViewProps) {
  const n = data.network || {};
  return <div className="space-y-5"><Unavailable data={n} /><Panel title="Tailscale" extra={<Timestamp data={data} category="network" />}><div className="hl-pad flex flex-wrap items-center gap-6"><Badge state={n.tailscale?.state} /><div className="text-sm text-zinc-300">{(n.tailscale?.ips || []).join(" · ") || "Address unavailable"}</div><span className="text-xs text-zinc-500">{typeof n.tailscale?.peers === "number" ? `${n.tailscale.peers} known peers` : "Peer count unknown"}</span></div><Unavailable data={n.tailscale} /></Panel>
    <Panel title="Network activity · Last 6 hours"><HistoryChart host={host} category="network" /></Panel>
    <Panel title="Interfaces"><div className="hl-table-wrap"><table className="hl-table"><thead><tr><th>Interface</th><th>Addresses</th><th>State</th><th>Receive</th><th>Transmit</th></tr></thead><tbody>{list(n.interfaces).map(iface => {
      const rates = n.rates?.[iface.ifname];
      const counters = n.counters?.[iface.ifname];
      return <tr key={iface.ifindex}><td><button className="hl-link" onClick={() => inspect(iface.ifname, iface)}>{iface.ifname}</button><div className="hl-sub">MTU {iface.mtu ?? "unknown"} · {iface.link_type}</div></td><td><div className="max-w-xs break-all text-xs">{list(iface.addr_info).map(x => `${x.local}/${x.prefixlen}`).join(" · ") || "No address reported"}</div></td><td><Badge state={iface.operstate} /></td><td>{rates ? `${bytes(rates.rx_bytes_per_second)}/s` : "Rate unknown"}<div className="hl-sub">Counter: {bytes(counters?.rx_bytes)}</div></td><td>{rates ? `${bytes(rates.tx_bytes_per_second)}/s` : "Rate unknown"}<div className="hl-sub">Counter: {bytes(counters?.tx_bytes)}</div></td></tr>;
    })}</tbody></table></div>{!list(n.interfaces).length && <Empty title="No interfaces reported" />}</Panel></div>;
}

export function SMBView({ host, data, action, inspect, logs }: ViewProps) {
  const smb = data.smb || {};
  const service = list(data.services?.services).find(s => ["smbd.service", "samba.service"].includes(s.name));
  const sessions = smb.sessions || {};
  return <div className="space-y-5"><Unavailable data={smb} /><Panel title="Samba service" extra={<Timestamp data={data} category="smb" />}><div className="hl-pad hl-toolbar"><Badge state={service?.active} /><span className="text-xs text-zinc-400 mr-auto">{service?.name || "Service not reported"}</span>{service && <><button className="hl-button" onClick={() => logs("service", service.name)}>Service logs</button><button className="hl-button" disabled={!host.management_enabled || !host.is_enabled || host.status !== "online" || !(host.config_json?.allowed_services || []).includes(service.name)} onClick={() => action({ kind: "service", target: service.name, name: "Samba", action: "restart" })}>Restart Samba</button></>}</div></Panel>
    <SMBShareManager key={host.id} host={host} />
    <Panel title="Discovered shares"><div className="hl-table-wrap"><table className="hl-table"><thead><tr><th>Share</th><th>Directory</th><th>Accessible to SSH account</th><th>Configuration</th></tr></thead><tbody>{list(smb.shares).map(s => <tr key={s.name}><td><strong>{s.name}</strong></td><td>{s.path || "Unknown"}</td><td><Badge state={s.accessible == null ? "unknown" : s.accessible ? "available" : "unavailable"} /></td><td>{s["read only"] != null ? s["read only"] === "No" ? "Writable in Samba config" : "Read only in Samba config" : "Not reported"}</td></tr>)}</tbody></table></div>{!list(smb.shares).length && <Empty title="No Samba shares reported" />}</Panel>
    <Panel title="Sessions & connected clients"><div className="hl-pad"><p className="text-xs text-zinc-500 mb-4">{smb.sessions_note || "Session visibility depends on the SSH account’s permissions."}</p>{sessions.unavailable ? <Unavailable data={sessions} /> : Object.keys(sessions).length ? <><button className="hl-button" onClick={() => inspect("SMB sessions", sessions)}>Inspect session data</button><pre className="hl-code mt-3">{pretty(sessions)}</pre></> : <Empty title="No session data reported">This does not imply that zero clients are connected.</Empty>}</div></Panel>
  </div>;
}

export function HistoryView({ host, data }: { host: Host; data: Data }) {
  const [category, setCategory] = useState("hardware");
  const [hours, setHours] = useState(24);
  const [shown, setShown] = useState(100);
  useEffect(() => { setShown(100); }, [category, hours, host.id]);
  const q = useQuery({ queryKey: ["homelab-history", host.id, category, hours], queryFn: () => apiFetch<Data[]>(`/homelab/hosts/${host.id}/history?category=${category}&hours=${hours}`), refetchInterval: 60000 });
  return <div className="space-y-5"><div className="hl-toolbar"><select aria-label="History category" className="hl-input hl-select" value={category} onChange={e => setCategory(e.target.value)}>{["hardware", "network", "docker", "services", "storage", "smb", "health"].map(x => <option value={x} key={x}>{x}</option>)}</select><select aria-label="History range" className="hl-input hl-select" value={hours} onChange={e => setHours(Number(e.target.value))}>{[1, 6, 24, 72, 168, 720].map(x => <option value={x} key={x}>Last {x < 24 ? `${x} hours` : `${x / 24} days`}</option>)}</select><span className="text-xs text-zinc-500">Retention: {host.config_json?.retention_days || 14} days · maximum 2,000 observations per query</span></div>
    {(category === "hardware" || category === "network") && <Panel title={category === "hardware" ? "CPU & memory" : "Network throughput"}><HistoryChart host={host} category={category} hours={hours} /></Panel>}
    <Panel title="Observed samples" extra={<Timestamp data={data} category={category} />}>{q.isPending ? <Empty title="Loading observations…" /> : q.isError ? <ErrorNote error={q.error} /> : !q.data?.length ? <Empty title="No samples in this range" /> : <><div className="hl-table-wrap max-h-[600px]"><table className="hl-table"><thead><tr><th>Observed at</th><th>{category === "hardware" ? "CPU" : "Category"}</th><th>{category === "hardware" ? "Memory" : "Measurement"}</th><th>Details</th></tr></thead><tbody>{[...q.data].reverse().slice(0, shown).map((x, i) => <tr key={`${x.observed_at}:${category}:${i}`}><td className="whitespace-nowrap">{when(x.observed_at)}</td><td>{category === "hardware" ? percent(x.data?.cpu_percent) : category}</td><td>{category === "hardware" ? `${bytes(x.data?.memory_used_bytes)} / ${bytes(x.data?.memory_total_bytes)}` : x.data?.unavailable ? "Unavailable" : "Observed"}</td><td><JsonDetails value={x.data} /></td></tr>)}</tbody></table></div><div className="hl-pad hl-toolbar text-xs text-zinc-500"><span className="mr-auto">Showing {Math.min(shown, q.data.length)} of {q.data.length} returned observations</span>{shown < q.data.length && <button className="hl-button" onClick={() => setShown(n => n + 100)}>Show older samples</button>}</div></>}</Panel>
  </div>;
}
