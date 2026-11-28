import React, { useState } from "react";
import { Server, CheckCircle2, AlertCircle, Loader2 } from "lucide-react";
import { normalizeServerUrl, saveServerUrl } from "../lib/serverConfig";

interface ServerSetupPageProps {
  initialUrl?: string;
  onConnected: () => void;
}

export const ServerSetupPage: React.FC<ServerSetupPageProps> = ({ initialUrl = "", onConnected }) => {
  const [url, setUrl] = useState(initialUrl);
  const [testing, setTesting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [verified, setVerified] = useState(false);

  const testAndConnect = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setVerified(false);
    const normalized = normalizeServerUrl(url);
    if (!normalized) {
      setError("Please enter your Nexus server URL (e.g. https://nexus-pc.tailnet.ts.net).");
      return;
    }

    setTesting(true);
    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 8000);
      const res = await fetch(`${normalized}/health`, { signal: controller.signal });
      clearTimeout(timeoutId);
      if (!res.ok) {
        throw new Error(`Server responded with HTTP ${res.status}`);
      }
      const body = await res.json().catch(() => ({}));
      if (body?.service && body.service !== "nexus-backend") {
        throw new Error("Server reached, but it does not look like a Nexus backend.");
      }
      await saveServerUrl(normalized);
      setVerified(true);
      onConnected();
    } catch (err: any) {
      if (err?.name === "AbortError") {
        setError("Connection timed out. Verify Tailscale is connected on this device and the server is running.");
      } else {
        setError(err?.message || "Unable to reach Nexus server.");
      }
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#09090b] p-5 text-zinc-100">
      <div className="w-full max-w-md rounded-2xl border border-zinc-800 bg-[#111115] p-6 space-y-5 shadow-2xl">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-lg shadow-indigo-600/30">
            <Server className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-white">Connect to Nexus Server</h1>
            <p className="text-xs text-zinc-400">Enter your private Tailscale HTTPS or LAN server address.</p>
          </div>
        </div>

        <form onSubmit={testAndConnect} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-zinc-300">Server URL</label>
            <input
              type="url"
              required
              autoCapitalize="none"
              autoCorrect="off"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://my-pc.tail1234.ts.net"
              className="w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2.5 text-sm text-white placeholder:text-zinc-600 focus:border-indigo-500 focus:outline-none"
            />
            <p className="mt-1.5 text-[11px] text-zinc-500">
              For remote access, enable Tailscale on this Android device and use your Tailscale Serve HTTPS URL.
            </p>
          </div>

          {error && (
            <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-400 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {verified && (
            <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              <span>Connected to Nexus server!</span>
            </div>
          )}

          <button
            type="submit"
            disabled={testing}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {testing ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            {testing ? "Testing Connection..." : "Test & Connect"}
          </button>
        </form>
      </div>
    </div>
  );
};
