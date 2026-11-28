import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search, Compass, Gamepad2, Film, BookOpen, Settings, Server } from "lucide-react";
import { apiFetch } from "../lib/api";
import { mediaTypeLabel } from "../lib/format";

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
}

const QUICK_ROUTES = [
  { label: "Home Dashboard", path: "/", icon: Compass },
  { label: "All Games", path: "/gaming/all", icon: Gamepad2 },
  { label: "Movies", path: "/watch/movies", icon: Film },
  { label: "Manga", path: "/read/manga", icon: BookOpen },
  { label: "Integrations", path: "/system/integrations", icon: Settings },
  { label: "Server Management", path: "/system/servers", icon: Server },
];

export const CommandPalette: React.FC<CommandPaletteProps> = ({ open, onClose }) => {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<any[]>([]);

  useEffect(() => {
    if (!open) {
      setQuery("");
      setResults([]);
      return;
    }
    const timer = setTimeout(async () => {
      if (!query.trim()) {
        setResults([]);
        return;
      }
      try {
        const res = await apiFetch<{ items: any[] }>(`/library?search=${encodeURIComponent(query)}&limit=8`);
        setResults(res.items || []);
      } catch {
        setResults([]);
      }
    }, 150);
    return () => clearTimeout(timer);
  }, [query, open]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/75 pt-24 px-4 backdrop-blur-sm" onClick={onClose}>
      <div
        className="w-full max-w-xl overflow-hidden rounded-2xl border border-zinc-800 bg-zinc-950 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-zinc-800 px-4 py-3">
          <Search className="h-4 w-4 text-zinc-400" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search games, movies, manga, or jump to a page..."
            className="w-full bg-transparent text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none"
          />
          <kbd className="rounded bg-zinc-900 px-1.5 py-0.5 text-[10px] text-zinc-500 border border-zinc-800">ESC</kbd>
        </div>

        <div className="max-h-96 overflow-y-auto p-2">
          {results.length > 0 && (
            <div className="mb-2">
              <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">Library Matches</div>
              {results.map((it) => (
                <button
                  key={it.id}
                  onClick={() => {
                    onClose();
                    navigate(`/item/${it.id}`);
                  }}
                  className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm text-zinc-200 hover:bg-zinc-900"
                >
                  <span className="truncate font-medium">{it.title}</span>
                  <span className="text-xs text-zinc-500">{mediaTypeLabel(it.media_type)}</span>
                </button>
              ))}
            </div>
          )}

          <div>
            <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">Quick Navigation</div>
            {QUICK_ROUTES.filter((r) => !query || r.label.toLowerCase().includes(query.toLowerCase())).map((r) => {
              const Icon = r.icon;
              return (
                <button
                  key={r.path}
                  onClick={() => {
                    onClose();
                    navigate(r.path);
                  }}
                  className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-zinc-300 hover:bg-zinc-900"
                >
                  <Icon className="h-4 w-4 text-zinc-500" />
                  <span>{r.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
