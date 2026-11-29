import { Preferences } from "@capacitor/preferences";
import { isNativeApp, recordLastSyncAt, resolveApiUrl } from "./serverConfig";

const TOKEN_KEY = "nexus_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export async function loadPersistedToken(): Promise<string | null> {
  const local = localStorage.getItem(TOKEN_KEY);
  if (local) return local;
  if (!isNativeApp()) return null;
  try {
    const { value } = await Preferences.get({ key: TOKEN_KEY });
    if (value) {
      localStorage.setItem(TOKEN_KEY, value);
      return value;
    }
  } catch {
    // ignore
  }
  return null;
}

export function setToken(token: string | null) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
    if (isNativeApp()) {
      Preferences.set({ key: TOKEN_KEY, value: token }).catch(() => {});
    }
  } else {
    localStorage.removeItem(TOKEN_KEY);
    if (isNativeApp()) {
      Preferences.remove({ key: TOKEN_KEY }).catch(() => {});
    }
  }
}

export class ApiHttpError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T = any>(path: string, options: RequestInit = {}, timeoutMs = 15000): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
  const cancel = () => controller.abort();
  options.signal?.addEventListener("abort", cancel, { once: true });
  if (options.signal?.aborted) controller.abort();
  let res: Response;
  try {
    res = await fetch(resolveApiUrl(path), {
      ...options,
      headers,
      signal: controller.signal,
    });
  } catch (err: any) {
    clearTimeout(timeoutId);
    options.signal?.removeEventListener("abort", cancel);
    if (options.signal?.aborted) throw err;
    window.dispatchEvent(new Event("nexus:unreachable"));
    if (err?.name === "AbortError") {
      throw new Error("Request timed out. Check your connection or Tailscale status.");
    }
    throw new Error(err?.message || "Unable to reach Nexus server.");
  }
  clearTimeout(timeoutId);
  options.signal?.removeEventListener("abort", cancel);

  if (res.status === 401) {
    setToken(null);
    window.dispatchEvent(new Event("nexus:unauthorized"));
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (Array.isArray(err.detail)) {
        msg = err.detail.map((d: any) => `${d.loc?.slice(-1)[0] || "field"}: ${d.msg}`).join("; ");
      } else if (typeof err.detail === "string") {
        msg = err.detail;
      }
    } catch {
      // ignore
    }
    throw new ApiHttpError(res.status, msg);
  }

  recordLastSyncAt();
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json();
}
