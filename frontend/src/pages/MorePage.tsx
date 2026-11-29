import React from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  Award,
  BarChart3,
  Calendar,
  Download,
  FolderKanban,
  Heart,
  LogOut,
  MessageSquare,
  Plug,
  Server,
  Settings,
  ChevronRight,
} from "lucide-react";
import { setToken } from "../lib/api";
import { getServerNameSync, getServerUrlSync, isNativeApp } from "../lib/serverConfig";

interface MorePageProps {
  onLogout: () => void;
}

export const MorePage: React.FC<MorePageProps> = ({ onLogout }) => {
  const navigate = useNavigate();
  const serverUrl = getServerUrlSync();
  const serverName = getServerNameSync();

  const sections = [
    {
      title: "Overview & Analytics",
      items: [
        { label: "Activity", desc: "Dated sessions & timeline", to: "/activity", icon: Activity, color: "text-indigo-400" },
        { label: "Statistics", desc: "Gaming, Watch & Read charts", to: "/statistics", icon: BarChart3, color: "text-emerald-400" },
        { label: "Calendar", desc: "52-week activity heatmap", to: "/calendar", icon: Calendar, color: "text-amber-400" },
      ],
    },
    {
      title: "Personal Library",
      items: [
        { label: "Favorites", desc: "Starred & hearted items", to: "/personal/favorites", icon: Heart, color: "text-rose-400" },
        { label: "Favorite Games", desc: "Your favorite games", to: "/gaming/favorites", icon: Heart, color: "text-rose-400" },
        { label: "Favorite Movies & Shows", desc: "Your favorite watch media", to: "/watch/favorites", icon: Heart, color: "text-rose-400" },
        { label: "Favorite Books", desc: "Your favorite manga, comics & books", to: "/read/favorites", icon: Heart, color: "text-rose-400" },
        { label: "Collections", desc: "Custom mixed-media lists", to: "/personal/collections", icon: FolderKanban, color: "text-sky-400" },
        { label: "Reviews", desc: "Personal ratings & notes", to: "/personal/reviews", icon: MessageSquare, color: "text-purple-400" },
        { label: "Yearly Recap", desc: "Annual entertainment summary", to: "/personal/recap", icon: Award, color: "text-yellow-400" },
      ],
    },
    {
      title: "Homelab & System",
      items: [
        { label: "Homelab & Servers", desc: "Hosts, Docker, services & monitors", to: "/homelab/overview", icon: Server, color: "text-cyan-400" },
        { label: "Integrations", desc: "Steam, Epic, Jellyfin & Komga", to: "/system/integrations", icon: Plug, color: "text-indigo-400" },
        { label: "Import / Export", desc: "Backup & restore JSON/CSV", to: "/system/import-export", icon: Download, color: "text-zinc-300" },
        { label: "Settings", desc: "Appearance, server URL & preferences", to: "/system/settings", icon: Settings, color: "text-zinc-300" },
      ],
    },
  ];

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">More</h1>
          <p className="text-xs text-zinc-400">Analytics, personal lists, homelab management & settings</p>
        </div>
        {isNativeApp() && serverUrl && (
          <div className="rounded-xl border border-zinc-800 bg-[#111115] px-3 py-1.5 text-right">
            <div className="text-[11px] font-semibold text-emerald-400">{serverName || "Connected Server"}</div>
            <div className="text-[10px] text-zinc-500 truncate max-w-[160px]">{serverUrl}</div>
          </div>
        )}
      </div>

      {sections.map((section) => (
        <section key={section.title} className="space-y-2.5">
          <h2 className="px-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">{section.title}</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {section.items.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.to}
                  type="button"
                  onClick={() => navigate(item.to)}
                  className="flex min-h-[56px] items-center justify-between gap-3 rounded-2xl border border-zinc-800 bg-[#111115] px-4 py-3 text-left transition active:scale-[0.99] hover:border-zinc-700"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-zinc-900 border border-zinc-800">
                      <Icon className={`h-4 w-4 ${item.color}`} />
                    </div>
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-white truncate">{item.label}</div>
                      <div className="text-[11px] text-zinc-400 truncate">{item.desc}</div>
                    </div>
                  </div>
                  <ChevronRight className="h-4 w-4 shrink-0 text-zinc-600" />
                </button>
              );
            })}
          </div>
        </section>
      ))}

      <button
        type="button"
        onClick={() => {
          setToken(null);
          onLogout();
        }}
        className="flex min-h-[48px] w-full items-center justify-center gap-2 rounded-2xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-xs font-semibold text-rose-300 hover:bg-rose-500/20"
      >
        <LogOut className="h-4 w-4" /> Sign Out of Nexus
      </button>
    </div>
  );
};
