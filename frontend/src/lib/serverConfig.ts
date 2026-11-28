import { Capacitor } from "@capacitor/core";
import { Preferences } from "@capacitor/preferences";

const SERVER_URL_KEY = "nexus_server_url";
const SERVER_NAME_KEY = "nexus_server_name";
const TRUSTED_LAN_HTTP_KEY = "nexus_trusted_lan_http";
const LAST_SYNC_KEY = "nexus_last_sync_at";

export function isNativeApp(): boolean {
  try {
    return Capacitor.isNativePlatform();
  } catch {
    return false;
  }
}

export function normalizeServerUrl(raw: string, allowHttp = true): string {
  let trimmed = raw.trim().replace(/\/+$/, "");
  if (!trimmed) return "";
  if (!/^https?:\/\//i.test(trimmed)) {
    const isPrivateIpOrLocal =
      /^(localhost|127\.0\.0\.1|10\.|192\.168\.|172\.(1[6-9]|2\d|3[0-1])\.)/i.test(trimmed);
    trimmed = `${isPrivateIpOrLocal && allowHttp ? "http" : "https"}://${trimmed}`;
  }
  return trimmed;
}

export function isHttpUrl(url: string): boolean {
  return /^http:\/\//i.test(url.trim());
}

export function getServerUrlSync(): string {
  if (!isNativeApp()) return "";
  return localStorage.getItem(SERVER_URL_KEY) || "";
}

export function getServerNameSync(): string {
  return localStorage.getItem(SERVER_NAME_KEY) || "";
}

export function getTrustedLanHttpSync(): boolean {
  return localStorage.getItem(TRUSTED_LAN_HTTP_KEY) === "true";
}

export function getLastSyncAtSync(): string | null {
  return localStorage.getItem(LAST_SYNC_KEY);
}

export function recordLastSyncAt(): void {
  const now = new Date().toISOString();
  localStorage.setItem(LAST_SYNC_KEY, now);
  window.dispatchEvent(new Event("nexus:reachable"));
}

export async function loadServerUrl(): Promise<string> {
  if (!isNativeApp()) return "";
  const local = localStorage.getItem(SERVER_URL_KEY);
  if (local) return local;
  try {
    const [{ value: urlVal }, { value: nameVal }, { value: lanVal }] = await Promise.all([
      Preferences.get({ key: SERVER_URL_KEY }),
      Preferences.get({ key: SERVER_NAME_KEY }),
      Preferences.get({ key: TRUSTED_LAN_HTTP_KEY }),
    ]);
    if (nameVal) localStorage.setItem(SERVER_NAME_KEY, nameVal);
    if (lanVal) localStorage.setItem(TRUSTED_LAN_HTTP_KEY, lanVal);
    if (urlVal) {
      localStorage.setItem(SERVER_URL_KEY, urlVal);
      return urlVal;
    }
  } catch {
    // ignore
  }
  return "";
}

export async function saveServerConfig(options: {
  url: string;
  displayName?: string;
  trustedLanHttp?: boolean;
}): Promise<string> {
  const normalized = normalizeServerUrl(options.url, options.trustedLanHttp ?? true);
  const name = (options.displayName || "").trim();
  const lan = Boolean(options.trustedLanHttp);

  if (normalized) {
    localStorage.setItem(SERVER_URL_KEY, normalized);
    if (name) localStorage.setItem(SERVER_NAME_KEY, name);
    else localStorage.removeItem(SERVER_NAME_KEY);
    localStorage.setItem(TRUSTED_LAN_HTTP_KEY, lan ? "true" : "false");

    if (isNativeApp()) {
      await Promise.all([
        Preferences.set({ key: SERVER_URL_KEY, value: normalized }).catch(() => {}),
        name
          ? Preferences.set({ key: SERVER_NAME_KEY, value: name }).catch(() => {})
          : Preferences.remove({ key: SERVER_NAME_KEY }).catch(() => {}),
        Preferences.set({ key: TRUSTED_LAN_HTTP_KEY, value: lan ? "true" : "false" }).catch(() => {}),
      ]);
    }
  } else {
    localStorage.removeItem(SERVER_URL_KEY);
    localStorage.removeItem(SERVER_NAME_KEY);
    localStorage.removeItem(TRUSTED_LAN_HTTP_KEY);
    if (isNativeApp()) {
      await Promise.all([
        Preferences.remove({ key: SERVER_URL_KEY }).catch(() => {}),
        Preferences.remove({ key: SERVER_NAME_KEY }).catch(() => {}),
        Preferences.remove({ key: TRUSTED_LAN_HTTP_KEY }).catch(() => {}),
      ]);
    }
  }
  window.dispatchEvent(new Event("nexus:server-url-changed"));
  return normalized;
}

export async function saveServerUrl(raw: string): Promise<string> {
  return saveServerConfig({
    url: raw,
    displayName: getServerNameSync(),
    trustedLanHttp: getTrustedLanHttpSync() || isHttpUrl(raw),
  });
}

export function resolveApiUrl(path: string): string {
  const base = getServerUrlSync();
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${base}/api/v1${normalizedPath}`;
}

export function resolveMediaUrl(url?: string | null): string | undefined {
  if (!url) return undefined;
  if (/^https?:\/\//i.test(url) || url.startsWith("data:") || url.startsWith("blob:")) {
    return url;
  }
  const base = getServerUrlSync();
  if (!base) return url;
  return url.startsWith("/") ? `${base}${url}` : `${base}/${url}`;
}
