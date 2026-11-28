import React, { useEffect, useState } from "react";
import { Sparkles, Lock, User as UserIcon } from "lucide-react";
import { apiFetch, setToken } from "../lib/api";

export const AuthPage: React.FC<{ onAuthSuccess: () => void }> = ({ onAuthSuccess }) => {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [hasUsers, setHasUsers] = useState<boolean | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [enableDemo, setEnableDemo] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    apiFetch<{ has_users: boolean }>("/auth/status")
      .then((res) => {
        setHasUsers(res.has_users);
        if (!res.has_users) {
          setMode("register");
        }
      })
      .catch(() => {});
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const path = mode === "login" ? "/auth/login" : "/auth/register";
      const body =
        mode === "login"
          ? { username, password }
          : { username, password, display_name: displayName || username, enable_demo: enableDemo };
      const res = await apiFetch<{ access_token: string }>(path, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setToken(res.access_token);
      onAuthSuccess();
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  const handleDemoLogin = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await apiFetch<{ access_token: string }>("/auth/demo-login", { method: "POST" });
      setToken(res.access_token);
      onAuthSuccess();
    } catch (err: any) {
      setError(err.message || "Demo login failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#09090b] px-4">
      <div className="w-full max-w-md rounded-2xl border border-zinc-800 bg-[#111115] p-8 shadow-2xl">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-lg font-bold text-white shadow-lg shadow-indigo-600/30">
            N
          </div>
          <div>
            <h1 className="text-xl font-semibold text-white">Nexus</h1>
            <p className="text-xs text-zinc-400">Personal Entertainment Operating System</p>
          </div>
        </div>

        <div className="mb-5 flex rounded-lg bg-zinc-900 p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`flex-1 rounded-md py-1.5 transition ${mode === "login" ? "bg-zinc-800 text-white" : "text-zinc-400"}`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => setMode("register")}
            className={`flex-1 rounded-md py-1.5 transition ${mode === "register" ? "bg-zinc-800 text-white" : "text-zinc-400"}`}
          >
            Create Account
          </button>
        </div>

        {hasUsers === false && (
          <div className="mb-4 rounded-lg border border-indigo-500/30 bg-indigo-500/10 px-3 py-2 text-xs text-indigo-200">
            First-time setup: create your local Nexus admin account or launch Demo Mode below.
          </div>
        )}

        {error && <div className="mb-4 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">{error}</div>}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">
              Username {mode === "register" && <span className="text-zinc-500">(min 3 characters)</span>}
            </label>
            <div className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2">
              <UserIcon className="h-4 w-4 text-zinc-500" />
              <input
                required
                minLength={mode === "register" ? 3 : 1}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full bg-transparent text-sm text-white focus:outline-none"
                placeholder="manoj"
              />
            </div>
          </div>

          {mode === "register" && (
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Display Name</label>
              <input
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-white focus:outline-none"
                placeholder="Manoj"
              />
            </div>
          )}

          <div>
            <label className="mb-1 block text-xs text-zinc-400">
              Password {mode === "register" && <span className="text-zinc-500">(min 6 characters)</span>}
            </label>
            <div className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2">
              <Lock className="h-4 w-4 text-zinc-500" />
              <input
                type="password"
                required
                minLength={mode === "register" ? 6 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full bg-transparent text-sm text-white focus:outline-none"
                placeholder="••••••••"
              />
            </div>
          </div>

          {mode === "register" && (
            <label className="flex items-center gap-2 text-xs text-zinc-400 cursor-pointer">
              <input type="checkbox" checked={enableDemo} onChange={(e) => setEnableDemo(e.target.checked)} className="rounded bg-zinc-900" />
              Populate with Demo Mode sample library
            </label>
          )}

          <button
            disabled={loading}
            type="submit"
            className="w-full rounded-lg bg-indigo-600 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500 disabled:opacity-50"
          >
            {loading ? "Please wait..." : mode === "login" ? "Sign In" : "Create Account"}
          </button>
        </form>

        <div className="mt-5 border-t border-zinc-800 pt-5">
          <button
            type="button"
            disabled={loading}
            onClick={handleDemoLogin}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-zinc-700 bg-zinc-900/80 py-2.5 text-xs font-medium text-zinc-200 transition hover:bg-zinc-800"
          >
            <Sparkles className="h-4 w-4 text-indigo-400" />
            Launch Instant Demo Mode
          </button>
        </div>
      </div>
    </div>
  );
};
