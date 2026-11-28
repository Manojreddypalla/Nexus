import React, { useEffect, useRef, useState } from "react";
import { apiFetch, getToken } from "../../lib/api";
import { getServerUrlSync, resolveApiUrl } from "../../lib/serverConfig";
import { Data, Host, list } from "./api";
import { Badge, Empty, ErrorNote, Field, Panel } from "./ui";

export function LogsView({ host, data, initial }: { host: Host; data: Data; initial?: { kind: string; target: string } }) {
  const [kind, setKind] = useState(initial?.kind || "container");
  const [target, setTarget] = useState(initial?.target || "");
  const [text, setText] = useState("");
  const [error, setError] = useState<any>();
  const [streaming, setStreaming] = useState(false);
  const [loading, setLoading] = useState(false);
  const [code, setCode] = useState<number | null>(null);
  const [follow, setFollow] = useState(true);
  const control = useRef<AbortController | null>(null);
  const output = useRef<HTMLPreElement>(null);
  const resources = kind === "container" ? list(data.docker?.containers).map(c => ({ id: c.id, name: c.name })) : list(data.services?.services).map(s => ({ id: s.name, name: s.name }));
  useEffect(() => { if (!target && resources.length) setTarget(resources[0].id); }, [resources, target]);
  useEffect(() => { control.current?.abort(); setStreaming(false); setLoading(false); setText(""); setCode(null); setError(null); return () => control.current?.abort(); }, [host.id, kind, target]);
  useEffect(() => { if (follow && output.current) output.current.scrollTop = output.current.scrollHeight; }, [text, follow]);
  function stop() { control.current?.abort(); setStreaming(false); }
  async function load() {
    stop(); setLoading(true); setError(null);
    const abort = new AbortController(); control.current = abort;
    try {
      const r = await apiFetch<Data>(`/homelab/hosts/${host.id}/logs?kind=${kind}&target=${encodeURIComponent(target)}`, { signal: abort.signal }, 60000);
      if (!abort.signal.aborted) { setText(r.text || ""); setCode(r.exit_code); }
    } catch (e) { if (!abort.signal.aborted) setError(e); }
    finally { if (!abort.signal.aborted) setLoading(false); }
  }
  async function stream() {
    stop(); const abort = new AbortController(); control.current = abort;
    setText(""); setCode(null); setError(null); setStreaming(true); setLoading(false);
    try {
      const response = await fetch(resolveApiUrl(`/homelab/hosts/${host.id}/logs/stream?kind=${kind}&target=${encodeURIComponent(target)}`), { headers: { Authorization: `Bearer ${getToken()}` }, signal: abort.signal });
      if (!response.ok) { const body = await response.json().catch(() => ({})); throw new Error(body.detail || `Streaming failed (${response.status})`); }
      if (!response.body) throw new Error("This browser does not support streamed responses.");
      const reader = response.body.getReader();
      const decoder = new TextDecoder(); let buffer = "";
      while (!abort.signal.aborted) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n"); buffer = events.pop() || "";
        for (const event of events) {
          const line = event.split("\n").find(x => x.startsWith("data: "));
          if (line) { const data = JSON.parse(line.slice(6)); if (typeof data.text === "string") setText(old => (old + data.text).slice(-64000)); }
        }
      }
    } catch (e) { if (!abort.signal.aborted) setError(e); }
    finally { if (control.current === abort) setStreaming(false); }
  }
  return <div className="space-y-4"><div className="hl-toolbar"><select aria-label="Log type" className="hl-input hl-select" value={kind} onChange={e => { setKind(e.target.value); setTarget(""); }}><option value="container">Docker container</option><option value="service">System service</option></select><select aria-label="Log resource" className="hl-input hl-select max-w-sm" value={target} onChange={e => setTarget(e.target.value)}><option value="">Choose a resource…</option>{resources.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select><button className="hl-button" onClick={load} disabled={!target || loading || !host.is_enabled}>{loading ? "Reading…" : "Load last 200 lines"}</button><button className={`hl-button ${streaming ? "hl-danger" : ""}`} disabled={!target || !host.is_enabled} onClick={streaming ? stop : stream}>{streaming ? "Stop live stream" : "Stream live"}</button></div>
    {error && <ErrorNote error={error} />}{code != null && code !== 0 && <div className="hl-notice">The log command returned exit code {code}. Output may describe a permission or availability problem.</div>}
    <Panel title="Log output" extra={<div className="hl-toolbar"><Badge state={streaming ? "streaming" : "stopped"} /><label className="hl-check"><input type="checkbox" checked={follow} onChange={e => setFollow(e.target.checked)} />Follow output</label></div>}><pre ref={output} className="hl-code border-0 rounded-none min-h-80 h-[55vh]" aria-live="off">{text || (streaming ? "Waiting for log output…" : "Choose a resource, then load or stream its logs.")}</pre></Panel>
    <p className="text-xs text-zinc-500">Live streams stop after two minutes. Reconnect deliberately. The browser retains at most 64,000 characters; empty output is not proof of permission to read logs.</p>
  </div>;
}

const stripAnsi = (value: string) => value.replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, "").replace(/\x1b\][^\x07]*(?:\x07|\x1b\\)/g, "").replace(/\r/g, "");
export function TerminalView({ host }: { host: Host }) {
  const [password, setPassword] = useState("");
  const [command, setCommand] = useState("");
  const [output, setOutput] = useState("");
  const [state, setState] = useState("disconnected");
  const [error, setError] = useState<any>();
  const socket = useRef<WebSocket | null>(null);
  const terminal = useRef<HTMLPreElement>(null);
  useEffect(() => () => { socket.current?.close(); }, [host.id]);
  useEffect(() => { if (terminal.current) terminal.current.scrollTop = terminal.current.scrollHeight; }, [output]);
  function connect(e: React.FormEvent) {
    e.preventDefault(); setError(null); setOutput(""); setState("connecting");
    const endpoint = new URL(`/api/v1/homelab/hosts/${host.id}/terminal`, getServerUrlSync() || window.location.origin);
    endpoint.protocol = endpoint.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(endpoint); socket.current = ws;
    ws.onopen = () => { ws.send(JSON.stringify({ token: getToken(), password })); setPassword(""); };
    ws.onmessage = e => { setState("connected"); setOutput(old => stripAnsi(old + String(e.data)).slice(-64000)); };
    ws.onerror = () => { setPassword(""); setError(new Error("Terminal connection failed. Check connectivity and server settings.")); };
    ws.onclose = e => { setPassword(""); setState("disconnected"); if (e.code === 1008) setError(new Error("Terminal access rejected. Verify your Nexus password and that terminal access is enabled.")); };
  }
  function send(value: string) { if (socket.current?.readyState === WebSocket.OPEN && state === "connected") socket.current.send(value); }
  return <Panel title="Optional browser terminal" extra={<Badge state={state} />}><div className="hl-pad space-y-4">
    {!host.terminal_enabled || !host.is_enabled ? <Empty title="Terminal access is disabled">Enable it explicitly in this server’s settings after securing SSH access. Ordinary monitoring and logs do not require terminal access.</Empty> : <>
      {error && <ErrorNote error={error} />}
      {state === "disconnected" ? <form onSubmit={connect} className="flex items-end gap-3"><Field label="Fresh Nexus password"><input type="password" className="hl-input" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></Field><button className="hl-button hl-primary">Connect to {host.name}</button></form> : <div className="hl-toolbar"><button className="hl-button hl-danger" onClick={() => socket.current?.close()}>Disconnect</button><button className="hl-button" onClick={() => send("\x03")} disabled={state !== "connected"}>Ctrl+C</button></div>}
      <pre ref={terminal} className="hl-code h-80" aria-live="off">{output || "Terminal output appears here after authentication."}</pre>
      <form className="flex gap-2" onSubmit={e => { e.preventDefault(); send(command + "\r"); setCommand(""); }}><input className="hl-input font-mono" aria-label="Terminal command" placeholder="Enter a command…" disabled={state !== "connected"} value={command} onChange={e => setCommand(e.target.value)} autoComplete="off" spellCheck={false} /><button className="hl-button" disabled={state !== "connected"}>Send</button></form>
      <p className="text-xs text-zinc-500">Line-oriented terminal to this configured server. Input idle timeout: five minutes. Full-screen terminal applications may require a local SSH client.</p>
    </>}
  </div></Panel>;
}
