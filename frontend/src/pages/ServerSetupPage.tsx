import React, { useState } from "react";
import { Server, CheckCircle2, AlertCircle, Loader2, ShieldAlert, Wifi } from "lucide-react";
import {
  getServerNameSync,
  getTrustedLanHttpSync,
  isHttpUrl,
  normalizeServerUrl,
  saveServerConfig,
} from "../lib/serverConfig";

interface ServerSetupPageProps {
  initialUrl?: string;
  onConnected: () => void;
}

interface ProbeResult {
  normalizedUrl: string;
  version: string;
  service: string;
  latencyMs: number;
}

export const ServerSetupPage: React.FC<ServerSetupPageProps> = ({ initialUrl = "", onConnected }) => {
  const [url, setUrl] = useState(initialUrl);
  const [displayName, setDisplayName] = useState(() => getServerNameSync());
  const [trustedLanHttp, setTrustedLanHttp] = useState(() => getTrustedLanHttpSync());
  const [testing, setTesting] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [probe, setProbe] = useState<ProbeResult | null>(null);

  const normalizedPreview = normalizeServerUrl(url, trustedLanHttp);
  const usingHttp = isHttpUrl(normalizedPreview);

  const runProbe = async (): Promise<ProbeResult | null> => {
    setError(null);
    setProbe(null);
    const normalized = normalizeServerUrl(url, trustedLanHttp);
    if (!normalized) {
      setError("Enter your Nexus server URL (e.g. https://my-pc.tailnet.ts.net or http://lan-ip:8000).");
      return null;
    }
    if (isHttpUrl(normalized) && !trustedLanHttp) {
      setError("Plain HTTP requires enabling Trusted LAN HTTP Mode below. Use HTTPS (Tailscale Serve) for remote connections.");
      return null;
    }

    const started = performance.now();
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 8000);
    try {
      const res = await fetch(`${normalized}/health`, { signal: controller.signal });
      clearTimeout(timeoutId);
      if (!res.ok) {
        throw new Error(`Server responded with HTTP ${res.status}`);
      }
      const body = await res.json().catch(() => ({}));
      if (body?.service && body.service !== "nexus-backend") {
        throw new Error("Server reached, but it does not look like a Nexus backend.");
      }
      const result: ProbeResult = {
        normalizedUrl: normalized,
        version: body?.version || "unknown",
        service: body?.service || "nexus-backend",
        latencyMs: Math.round(performance.now() - started),
      };
      setProbe(result);
      return result;
    } catch (err: any) {
      clearTimeout(timeoutId);
      if (err?.name === "AbortError") {
        setError("Connection timed out. Verify Tailscale is connected on this device and the Nexus backend is running.");
      } else {
        setError(err?.message || "Unable to reach Nexus server.");
      }
      return null;
    }
  };

  const handleTest = async () => {
    setTesting(true);
    await runProbe();
    setTesting(false);
  };

  const handleConnect = async (e: React.FormEvent) => {
    e.preventDefault();
    setConnecting(true);
    const result = probe && probe.normalizedUrl === normalizedPreview ? probe : await runProbe();
    if (result) {
      await saveServerConfig({
        url: result.normalizedUrl,
        displayName,
        trustedLanHttp,
      });
      onConnected();
    }
    setConnecting(false);
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#09090b] p-5 pt-safe pb-safe text-zinc-100">
      <div className="w-full max-w-md rounded-2xl border border-zinc-800 bg-[#111115] p-6 space-y-5 shadow-2xl">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-lg shadow-indigo-600/30">
            <Server className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-white">Connect to Nexus Server</h1>
            <p className="text-xs text-zinc-400">Tailscale HTTPS, MagicDNS, or local LAN address.</p>
          </div>
        </div>

        <form onSubmit={handleConnect} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-zinc-300">Server Display Name (Optional)</label>
            <input
              type="text"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="e.g. Home Server"
              className="w-full min-h-[44px] rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2.5 text-sm text-white placeholder:text-zinc-600 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-zinc-300">Nexus Server URL</label>
            <input
              type="text"
              inputMode="url"
              required
              autoCapitalize="none"
              autoCorrect="off"
              value={url}
              onChange={(e) => {
                setUrl(e.target.value);
                setProbe(null);
              }}
              placeholder="https://my-pc.tail1234.ts.net"
              className="w-full min-h-[44px] rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2.5 text-sm text-white placeholder:text-zinc-600 focus:border-indigo-500 focus:outline-none"
            />
            <p className="mt-1.5 text-[11px] text-zinc-500">
              Use the official Tailscale Android app for remote VPN access. HTTPS certificate verification stays enabled.
            </p>
          </div>

          <label className="flex items-start gap-2.5 rounded-xl border border-zinc-800 bg-zinc-900/60 p-3 text-xs cursor-pointer">
            <input
              type="checkbox"
              checked={trustedLanHttp}
              onChange={(e) => {
                setTrustedLanHttp(e.target.checked);
                setProbe(null);
              }}
              className="mt-0.5 rounded border-zinc-700"
            />
            <span className="text-zinc-300">
              <strong className="text-white block">Trusted LAN HTTP Mode</strong>
              <span className="text-[11px] text-zinc-400">
                Allow unencrypted <code className="text-zinc-300">http://</code> on your private home network or Tailscale IP.
              </span>
            </span>
          </label>

          {usingHttp && trustedLanHttp && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-[11px] text-amber-200">
              <ShieldAlert className="h-4 w-4 shrink-0 text-amber-400 mt-0.5" />
              <span>HTTP traffic is unencrypted on your local LAN. Prefer Tailscale Serve HTTPS for remote access.</span>
            </div>
          )}

          {error && (
            <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-400 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {probe && (
            <div className="flex items-start gap-2.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400 mt-0.5" />
              <div className="space-y-0.5">
                <div className="font-semibold">Nexus backend reachable ({probe.latencyMs} ms)</div>
                <div className="text-[11px] text-emerald-300/80">
                  Service: {probe.service} · API v{probe.version} · Compatible
                </div>
              </div>
            </div>
          )}

          <div className="grid grid-cols-2 gap-2.5 pt-1">
            <button
              type="button"
              onClick={handleTest}
              disabled={testing || connecting}
              className="flex min-h-[44px] items-center justify-center gap-2 rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-2.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800 disabled:opacity-50"
            >
              {testing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wifi className="h-4 w-4" />}
              {testing ? "Testing..." : "Test Connection"}
            </button>
            <button
              type="submit"
              disabled={testing || connecting}
              className="flex min-h-[44px] items-center justify-center gap-2 rounded-xl bg-indigo-600 px-3 py-2.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {connecting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              {connecting ? "Connecting..." : "Connect"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
