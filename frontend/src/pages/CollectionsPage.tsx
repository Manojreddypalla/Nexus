import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { FolderKanban, Plus } from "lucide-react";
import { apiFetch } from "../lib/api";

export const CollectionsPage: React.FC = () => {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [showCreate, setShowCreate] = useState(false);

  const { data: collections } = useQuery({
    queryKey: ["collections"],
    queryFn: () => apiFetch<any[]>("/collections"),
  });

  const { data: detail } = useQuery({
    queryKey: ["collection", selectedId],
    queryFn: () => apiFetch<any>(`/collections/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/collections", {
      method: "POST",
      body: JSON.stringify({ name, description: desc }),
    });
    setName("");
    setDesc("");
    setShowCreate(false);
    qc.invalidateQueries({ queryKey: ["collections"] });
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Mixed-Media Collections</h1>
          <p className="text-xs text-zinc-400">Group games, movies, anime, manga, and comics together.</p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-500"
        >
          <Plus className="h-3.5 w-3.5" /> New Collection
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {(collections || []).map((c) => (
          <div
            key={c.id}
            onClick={() => setSelectedId(c.id)}
            className={`cursor-pointer rounded-2xl border p-5 transition ${
              selectedId === c.id ? "border-indigo-500 bg-indigo-500/10" : "border-zinc-800 bg-[#111115] hover:border-zinc-700"
            }`}
          >
            <div className="flex items-center justify-between">
              <FolderKanban className="h-5 w-5 text-indigo-400" />
              <span className="text-xs text-zinc-400">{c.item_count} items</span>
            </div>
            <h3 className="mt-3 text-base font-semibold text-white">{c.name}</h3>
            <p className="mt-1 text-xs text-zinc-400 line-clamp-2">{c.description || "Custom collection"}</p>
          </div>
        ))}
      </div>

      {detail && (
        <div className="rounded-2xl border border-zinc-800 bg-[#111115] p-6 space-y-4">
          <h2 className="text-lg font-semibold text-white">{detail.name}</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
            {detail.items.map((it: any) => (
              <div
                key={it.id}
                onClick={() => navigate(`/item/${it.id}`)}
                className="cursor-pointer rounded-xl border border-zinc-800 bg-zinc-900/60 p-3 hover:border-zinc-700"
              >
                <div className="text-sm font-medium text-white truncate">{it.title}</div>
                <div className="text-[11px] text-zinc-500 uppercase mt-0.5">{it.media_type} · {it.source}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
          <form onSubmit={handleCreate} className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <h2 className="text-lg font-semibold text-white">Create Collection</h2>
            <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Collection Name" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" />
            <textarea value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Description" className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowCreate(false)} className="px-4 py-2 text-xs text-zinc-400">Cancel</button>
              <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white">Create</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
