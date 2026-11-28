import { Capacitor } from "@capacitor/core";
import { Preferences } from "@capacitor/preferences";

const SERVER_URL_KEY = "nexus_server_url";

export function isNativeApp(): boolean {
  try {
    return Capacitor.isNativePlatform();
  } catch {
    return false;
  }
}

export function normalizeServerUrl(raw: string): string {
  let trimmed = raw.trim().replace(/\/+$/, "");
  if (!trimmed) return "";
  if (!/^https?:\/\//i.test(trimmed)) {
    trimmed = `https://${trimmed}`;
  }
  return trimmed;
}

export function getServerUrlSync(): string {
  if (!isNativeApp()) return "";
  return localStorage.getItem(SERVER_URL_KEY) || "";
}

export async function loadServerUrl(): Promise<string> {
  if (!isNativeApp()) return "";
  const local = localStorage.getItem(SERVER_URL_KEY);
  if (local) return local;
  try {
    const { value } = await Preferences.get({ key: SERVER_URL_KEY });
    if (value) {
      localStorage.setItem(SERVER_URL_KEY, value);
      return value;
    }
  } catch {
    // ignore
  }
  return "";
}

export async function saveServerUrl(raw: string): Promise<string> {
  const normalized = normalizeServerUrl(raw);
  if (normalized) {
    localStorage.setItem(SERVER_URL_KEY, normalized);
    if (isNativeApp()) {
      await Preferences.set({ key: SERVER_URL_KEY, value: normalized }).catch(() => {});
    }
  } else {
    localStorage.removeItem(SERVER_URL_KEY);
    if (isNativeApp()) {
      await Preferences.remove({ key: SERVER_URL_KEY }).catch(() => {});
    }
  }
  window.dispatchEvent(new Event("nexus:server-url-changed"));
  return normalized;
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
