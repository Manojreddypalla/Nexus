import { apiFetch } from "../../lib/api";

export type Data = Record<string, any>;
export interface Host {
  id: string; name: string; hostname: string; port: number; username: string;
  host_key_fingerprint: string; is_enabled: boolean; management_enabled: boolean; terminal_enabled: boolean;
  status: string; last_error: string | null; last_success_at: string | null; last_attempt_at: string | null;
  config_json: Data; snapshot: Data;
}
export interface Monitor {
  id: string; name: string; url: string; kind: string; host_id?: string | null; is_enabled: boolean; status: string;
  last_checked_at: string | null; last_success_at: string | null; latency_ms: number | null;
  availability_percent: number | null; interval_seconds: number; outages: Data[];
}
export type Section = "overview" | "servers" | "containers" | "compose" | "services" | "storage" | "network" | "smb" | "ssh" | "logs" | "history";
export const sections: { id: Section; title: string; description: string }[] = [
  { id: "overview", title: "Overview", description: "Your infrastructure, at a glance." },
  { id: "servers", title: "Servers", description: "Connected hosts and application availability." },
  { id: "containers", title: "Docker Containers", description: "Inspect workloads, health, resources and logs." },
  { id: "compose", title: "Compose Stacks", description: "Existing Compose projects and their containers." },
  { id: "services", title: "System Services", description: "Systemd status and explicitly approved controls." },
  { id: "storage", title: "Storage", description: "Mounted filesystems, devices and reported drive health." },
  { id: "network", title: "Network", description: "Interfaces, measured traffic and private connectivity." },
  { id: "smb", title: "SMB Shares", description: "Discovered shares, accessibility and reported sessions." },
  { id: "ssh", title: "SSH Connections", description: "Trusted connections, monitoring settings and optional terminal." },
  { id: "logs", title: "Logs", description: "Bounded system and container logs from your selected server." },
  { id: "history", title: "Monitoring History", description: "Actual observations, with unknown gaps preserved." },
];
export const intervals: Record<string, number> = { hardware: 30, docker: 30, services: 60, storage: 300, network: 30, smb: 60, health: 900 };
export const list = (value: any): Data[] => Array.isArray(value) ? value : [];
export const pretty = (value: any) => JSON.stringify(value, null, 2);
export const bytes = (n: any): string => {
  if (typeof n !== "number" || !Number.isFinite(n) || n < 0) return "Unavailable";
  if (!n) return "0 B";
  const units = ["B", "KiB", "MiB", "GiB", "TiB"];
  const power = Math.min(4, Math.floor(Math.log(n) / Math.log(1024)));
  return `${(n / 1024 ** power).toLocaleString(undefined, { maximumFractionDigits: power ? 1 : 0 })} ${units[power]}`;
};
export const percent = (n: any) => typeof n === "number" && Number.isFinite(n) ? `${n.toFixed(1)}%` : "Unavailable";
export const ratio = (used: any, total: any): number | null => typeof used === "number" && typeof total === "number" && total > 0 ? Math.min(100, Math.max(0, used / total * 100)) : null;
// SQLite may serialize stored UTC datetimes without a suffix; PostgreSQL returns
// explicit offsets. Interpret both consistently rather than shifting by local TZ.
export const instant = (value: string) => Date.parse(/T/.test(value) && !/(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value + "Z" : value);
export const when = (value?: string | null) => value && !Number.isNaN(instant(value)) ? new Date(instant(value)).toLocaleString() : "Not yet observed";
export const ago = (value?: string | null) => {
  if (!value || Number.isNaN(instant(value))) return "No observations";
  const seconds = Math.max(0, Math.floor((Date.now() - instant(value)) / 1000));
  return seconds < 60 ? `${seconds}s ago` : seconds < 3600 ? `${Math.floor(seconds / 60)}m ago` : `${Math.floor(seconds / 3600)}h ago`;
};
export const shortDuration = (n: any) => typeof n === "number" && n >= 0 ? `${Math.floor(n / 86400)}d ${Math.floor(n % 86400 / 3600)}h ${Math.floor(n % 3600 / 60)}m` : "Unavailable";
export const request = <T = any>(path: string, body?: any, method = "POST", timeoutMs = 15000) => apiFetch<T>(`/homelab${path}`, { method, ...(body !== undefined ? { body: JSON.stringify(body) } : {}) }, timeoutMs);
export const protectedServices = new Set(["ssh.service", "sshd.service", "docker.service", "tailscaled.service", "NetworkManager.service", "systemd-networkd.service"]);
export function containerLink(host: Host, container: Data): string | null {
  const matches = [...String(container.ports || "").matchAll(/(?:0\.0\.0\.0|127\.0\.0\.1|\[::\]|[\d.]+):(\d+)->(\d+)\/tcp/g)];
  // Only known HTTP ports; an arbitrary published TCP socket is not a web app.
  const match = matches.find(x => [80, 443, 3000, 5000, 8080, 8096, 2283, 25600, 8989, 9696].includes(Number(x[2])));
  if (!match) return null;
  const hostname = host.hostname.includes(":") ? `[${host.hostname}]` : host.hostname;
  return `${Number(match[2]) === 443 ? "https" : "http"}://${hostname}:${match[1]}`;
}
