import { resolveApiUrl } from "./serverConfig";

export function getToken(): string | null {
  return localStorage.getItem("nexus_token");
}

export function setToken(token: string | null) {
  if (token) {
    localStorage.setItem("nexus_token", token);
  } else {
    localStorage.removeItem("nexus_token");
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
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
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
    throw new Error(msg);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json();
}
