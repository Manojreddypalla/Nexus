import React, { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Home,
  Activity,
  BarChart3,
  Calendar,
  Gamepad2,
  Clock,
  Play,
  CheckCircle2,
  Layers,
  Bookmark,
  Film,
  Tv,
  Sparkles,
  BookOpen,
  Heart,
  FolderKanban,
  MessageSquare,
  Award,
  Plug,
  Server,
  Download,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  LogOut,
} from "lucide-react";
import { CommandPalette } from "./CommandPalette";
import { setToken } from "../lib/api";

interface NavItem {
  label: string;
  to: string;
  icon: React.FC<{ className?: string }>;
}

const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: "Overview",
    items: [
      { label: "Home", to: "/", icon: Home },
      { label: "Activity", to: "/activity", icon: Activity },
      { label: "Statistics", to: "/statistics", icon: BarChart3 },
      { label: "Calendar", to: "/calendar", icon: Calendar },
    ],
  },
  {
    title: "Gaming",
    items: [
      { label: "All Games", to: "/gaming/all", icon: Gamepad2 },
      { label: "Recently Played", to: "/gaming/recent", icon: Clock },
      { label: "Currently Playing", to: "/gaming/playing", icon: Play },
      { label: "Completed", to: "/gaming/completed", icon: CheckCircle2 },
      { label: "Backlog", to: "/gaming/backlog", icon: Layers },
      { label: "Wishlist", to: "/gaming/wishlist", icon: Bookmark },
    ],
  },
  {
    title: "Watch",
    items: [
      { label: "Movies", to: "/watch/movies", icon: Film },
      { label: "TV Shows", to: "/watch/shows", icon: Tv },
      { label: "Anime", to: "/watch/anime", icon: Sparkles },
      { label: "Continue Watching", to: "/watch/continue", icon: Play },
      { label: "Watchlist", to: "/watch/watchlist", icon: Bookmark },
    ],
  },
  {
    title: "Read",
    items: [
      { label: "Manga", to: "/read/manga", icon: BookOpen },
      { label: "Comics", to: "/read/comics", icon: BookOpen },
      { label: "Continue Reading", to: "/read/continue", icon: Play },
      { label: "Reading List", to: "/read/list", icon: Bookmark },
      { label: "Completed Series", to: "/read/completed", icon: CheckCircle2 },
    ],
  },
  {
    title: "Personal",
    items: [
      { label: "Favorites", to: "/personal/favorites", icon: Heart },
      { label: "Collections", to: "/personal/collections", icon: FolderKanban },
      { label: "Reviews", to: "/personal/reviews", icon: MessageSquare },
      { label: "Yearly Recap", to: "/personal/recap", icon: Award },
    ],
  },
  {
    title: "System",
    items: [
      { label: "Integrations", to: "/system/integrations", icon: Plug },
      { label: "Server Management", to: "/system/servers", icon: Server },
      { label: "Import / Export", to: "/system/import-export", icon: Download },
      { label: "Settings", to: "/system/settings", icon: Settings },
    ],
  },
];

export const Layout: React.FC<{ appName?: string; onLogout: () => void }> = ({ appName = "Nexus", onLogout }) => {
  const [collapsed, setCollapsed] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      } else if (e.key === "Escape") {
        setPaletteOpen(false);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  return (
    <div className="flex min-h-screen bg-[#09090b] text-zinc-100">
      <aside
        className={`sticky top-0 flex h-screen flex-col border-r border-zinc-800/80 bg-[#0d0d11] transition-all duration-200 ${
          collapsed ? "w-16" : "w-60"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-zinc-800/80 px-3">
          {!collapsed && (
            <button onClick={() => navigate("/")} className="flex items-center gap-2.5 text-left">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-600 font-bold text-white text-sm shadow-md shadow-indigo-600/30">
                N
              </div>
              <span className="font-semibold tracking-tight text-white">{appName}</span>
            </button>
          )}
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-3 space-y-4">
          {NAV_GROUPS.map((group) => (
            <div key={group.title}>
              {!collapsed && (
                <div className="mb-1 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                  {group.title}
                </div>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === "/"}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[13px] font-medium transition ${
                          isActive
                            ? "bg-indigo-600/15 text-indigo-400 border border-indigo-500/20"
                            : "text-zinc-400 hover:bg-zinc-800/60 hover:text-zinc-100"
                        }`
                      }
                      title={collapsed ? item.label : undefined}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-zinc-800/80 p-2">
          <button
            onClick={() => {
              setToken(null);
              onLogout();
            }}
            className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[13px] text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
          >
            <LogOut className="h-4 w-4 shrink-0" />
            {!collapsed && <span>Sign out</span>}
          </button>
        </div>
      </aside>

      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-zinc-800/80 bg-[#09090b]/85 px-6 backdrop-blur-md">
          <button
            onClick={() => setPaletteOpen(true)}
            className="flex w-full max-w-md items-center justify-between rounded-lg border border-zinc-800 bg-zinc-900/70 px-3 py-1.5 text-xs text-zinc-400 hover:border-zinc-700 hover:text-zinc-200"
          >
            <span className="flex items-center gap-2">
              <Search className="h-3.5 w-3.5" />
              Search library or jump anywhere...
            </span>
            <kbd className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-400">Ctrl+K</kbd>
          </button>
          <div className="ml-4 flex items-center gap-2 text-xs text-zinc-500">
            <span className="hidden sm:inline">Personal Entertainment OS</span>
          </div>
        </header>

        <main className="flex-1 p-6">
          <Outlet />
        </main>
      </div>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
};
