import React, { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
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
  Radio,
  Sparkles,
  EyeOff,
  SkipForward,
  Menu,
  ChevronDown,
  Container,
  HardDrive,
  Network,
  Terminal,
  FileText,
  History,
  FolderOpen,
  SlidersHorizontal,
  WifiOff,
  RefreshCw,
} from "lucide-react";
import { App as CapApp } from "@capacitor/app";
import { Network as CapNetwork } from "@capacitor/network";
import { StatusBar, Style } from "@capacitor/status-bar";
import { CommandPalette } from "./CommandPalette";
import { apiFetch, setToken } from "../lib/api";
import { getLastSyncAtSync, isNativeApp } from "../lib/serverConfig";

interface NavItem {
  label: string;
  to: string;
  icon: React.FC<{ className?: string }>;
}

export const Layout: React.FC<{ appName?: string; onLogout: () => void }> = ({ appName = "Nexus", onLogout }) => {
  const [collapsed, setCollapsed] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [isOffline, setIsOffline] = useState(typeof navigator !== "undefined" ? !navigator.onLine : false);
  const [serverUnreachable, setServerUnreachable] = useState(false);
  const [lastSyncAt, setLastSyncAt] = useState<string | null>(() => getLastSyncAtSync());
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  const sidebar = useRef<HTMLElement>(null);
  useEffect(() => {
    if (location.pathname.startsWith("/homelab/")) sidebar.current?.querySelector('[aria-current="page"]')?.scrollIntoView({ block: "nearest" });
  }, [location.pathname]);
  const [closedGroups, setClosedGroups] = useState<string[]>(() => {
    try { return JSON.parse(localStorage.getItem("nexus_closed_nav_groups") || "[]"); } catch { return []; }
  });
  function toggleGroup(title: string) {
    setClosedGroups(old => { const next = old.includes(title) ? old.filter(x => x !== title) : [...old, title]; localStorage.setItem("nexus_closed_nav_groups", JSON.stringify(next)); return next; });
  }

  useEffect(() => {
    const onReachable = () => {
      setServerUnreachable(false);
      setLastSyncAt(getLastSyncAtSync());
    };
    const onUnreachable = () => setServerUnreachable(true);
    const onOnline = () => setIsOffline(false);
    const onOffline = () => setIsOffline(true);

    window.addEventListener("nexus:reachable", onReachable);
    window.addEventListener("nexus:unreachable", onUnreachable);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("nexus:reachable", onReachable);
      window.removeEventListener("nexus:unreachable", onUnreachable);
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  useEffect(() => {
    if (!isNativeApp()) return;
    StatusBar.setOverlaysWebView({ overlay: true }).catch(() => {});
    StatusBar.setStyle({ style: Style.Dark }).catch(() => {});

    let backHandle: any;
    let stateHandle: any;
    let netHandle: any;

    CapApp.addListener("backButton", ({ canGoBack }) => {
      if (paletteOpen) {
        setPaletteOpen(false);
      } else if (canGoBack) {
        navigate(-1);
      } else {
        CapApp.exitApp();
      }
    }).then((h) => {
      backHandle = h;
    });

    CapApp.addListener("appStateChange", ({ isActive }) => {
      if (isActive) {
        qc.invalidateQueries();
      }
    }).then((h) => {
      stateHandle = h;
    });

    CapNetwork.getStatus().then((status) => setIsOffline(!status.connected)).catch(() => {});
    CapNetwork.addListener("networkStatusChange", (status) => {
      setIsOffline(!status.connected);
      if (status.connected) {
        setServerUnreachable(false);
        qc.invalidateQueries();
      }
    }).then((h) => {
      netHandle = h;
    });

    return () => {
      backHandle?.remove?.();
      stateHandle?.remove?.();
      netHandle?.remove?.();
    };
  }, [paletteOpen, navigate, qc]);

  const { data: jfLibs } = useQuery({
    queryKey: ["provider-libraries", "jellyfin"],
    queryFn: () => apiFetch<any[]>("/providers/libraries?provider_type=jellyfin&video_only=true"),
  });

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

  const navGroups: { title: string; items: NavItem[] }[] = [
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
        { label: "Favorite Games", to: "/gaming/favorites", icon: Heart },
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
        { label: "All Media", to: "/watch/all", icon: Film },
        { label: "Favorite Movies & Shows", to: "/watch/favorites", icon: Heart },
        { label: "Continue Watching", to: "/watch/continue", icon: Play },
        { label: "Next Up", to: "/watch/next-up", icon: SkipForward },
        { label: "Now Watching", to: "/watch/now", icon: Radio },
        { label: "Recently Watched", to: "/watch/recent", icon: Clock },
        { label: "Watched", to: "/watch/watched", icon: CheckCircle2 },
        { label: "Unwatched", to: "/watch/unwatched", icon: EyeOff },
        { label: "Recently Added", to: "/watch/added", icon: Sparkles },
        { label: "Watchlist", to: "/watch/watchlist", icon: Bookmark },
      ],
    },
    ...(jfLibs && jfLibs.length > 0
      ? [
          {
            title: "Jellyfin Libraries",
            items: jfLibs.map((l) => ({
              label: l.display_name,
              to: `/watch/library/${l.id}`,
              icon: Film,
            })),
          },
        ]
      : []),
    {
      title: "Read",
      items: [
        { label: "All Books", to: "/read/all", icon: BookOpen },
        { label: "Favorite Books", to: "/read/favorites", icon: Heart },
        { label: "Continue Reading", to: "/read/continue", icon: Play },
        { label: "Recently Read", to: "/read/recent", icon: Clock },
        { label: "Currently Reading", to: "/read/reading", icon: BookOpen },
        { label: "Completed", to: "/read/completed", icon: CheckCircle2 },
        { label: "Unread", to: "/read/unread", icon: EyeOff },
        { label: "Recently Added", to: "/read/added", icon: Sparkles },
        { label: "Reading List", to: "/read/list", icon: Bookmark },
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
    ...(!isNativeApp() ? [{
      title: "Home Server",
      items: [
        { label: "Overview", to: "/homelab/overview", icon: Server },
        { label: "Servers", to: "/homelab/servers", icon: Layers },
        { label: "Docker Containers", to: "/homelab/containers", icon: Container },
        { label: "Compose Stacks", to: "/homelab/compose", icon: FolderKanban },
        { label: "System Services", to: "/homelab/services", icon: SlidersHorizontal },
        { label: "Storage", to: "/homelab/storage", icon: HardDrive },
        { label: "Network", to: "/homelab/network", icon: Network },
        { label: "SMB Shares", to: "/homelab/smb", icon: FolderOpen },
        { label: "SSH Connections", to: "/homelab/ssh", icon: Terminal },
        { label: "Logs", to: "/homelab/logs", icon: FileText },
        { label: "Monitoring History", to: "/homelab/history", icon: History },
      ],
    }] : []),
    {
      title: "System",
      items: [
        { label: "Integrations", to: "/system/integrations", icon: Plug },
        ...(isNativeApp() ? [{ label: "Server Management", to: "/system/servers", icon: Server }] : []),
        { label: "Import / Export", to: "/system/import-export", icon: Download },
        { label: "Settings", to: "/system/settings", icon: Settings },
      ],
    },
  ];

  return (
    <div className="flex min-h-screen bg-[#09090b] bg-[radial-gradient(ellipse_at_top,_rgba(99,102,241,0.10),_transparent_50%)] text-zinc-100">
      {/* Desktop & Tablet Sidebar / Rail */}
      <aside
        className={`hidden md:flex sticky top-0 h-screen flex-col border-r border-zinc-800/80 bg-[#0d0d11] transition-all duration-200 ${
          collapsed ? "w-16" : "md:w-16 lg:w-60"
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

        <nav ref={sidebar} className="flex-1 overflow-y-auto px-2 py-3 space-y-4">
          {navGroups.map((group) => (
            <div key={group.title}>
              {!collapsed && (
                <button type="button" onClick={() => toggleGroup(group.title)} aria-expanded={!closedGroups.includes(group.title)} className={`mb-1 flex w-full items-center justify-between px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider hover:text-zinc-300 ${group.items.some(x => location.pathname === x.to) ? "text-indigo-400" : "text-zinc-500"}`}>
                  {group.title}<ChevronDown className={`h-3 w-3 transition-transform ${closedGroups.includes(group.title) ? "-rotate-90" : ""}`} />
                </button>
              )}
              <div className={`space-y-0.5 ${!collapsed && closedGroups.includes(group.title) ? "hidden" : ""}`}>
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
        <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-white/[0.06] bg-[#09090b]/80 px-4 py-2.5 pt-[max(0.75rem,env(safe-area-inset-top))] md:px-6 backdrop-blur-xl">
          <button
            type="button"
            onClick={() => navigate("/")}
            className="flex md:hidden h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 font-bold text-white text-sm shadow-lg shadow-indigo-500/25"
          >
            N
          </button>
          <button
            onClick={() => setPaletteOpen(true)}
            className="flex w-full max-w-md items-center justify-between rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-2 text-xs text-zinc-400 hover:border-white/20 hover:text-zinc-200"
          >
            <span className="flex items-center gap-2 truncate">
              <Search className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">Search library or jump anywhere...</span>
            </span>
            <kbd className="hidden sm:inline rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-400">Ctrl+K</kbd>
          </button>
          <div className="hidden md:flex ml-4 items-center gap-2 text-xs text-zinc-500">
            <span>Nexus v0.3</span>
          </div>
        </header>

        {(isOffline || serverUnreachable) && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
            <div className="flex items-center gap-2">
              <WifiOff className="h-4 w-4 shrink-0 text-amber-400" />
              <span>
                {isOffline ? "Device is offline." : "Nexus server unreachable."}{" "}
                <span className="text-amber-300/80">
                  Showing cached read-only data
                  {lastSyncAt ? ` · Last synced ${new Date(lastSyncAt).toLocaleString()}` : ""}.
                </span>
              </span>
            </div>
            <button
              type="button"
              onClick={() => {
                setServerUnreachable(false);
                qc.invalidateQueries();
              }}
              className="flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/20 px-2.5 py-1 text-[11px] font-medium text-amber-100 hover:bg-amber-500/30"
            >
              <RefreshCw className="h-3 w-3" /> Retry
            </button>
          </div>
        )}

        <main className="flex-1 p-4 md:p-6 pb-28 md:pb-6">
          <React.Suspense fallback={<div role="status" className="animate-pulse rounded-2xl border border-zinc-800 bg-zinc-900/50 p-8 text-sm text-zinc-400">Loading page…</div>}>
            <Outlet />
          </React.Suspense>
        </main>
      </div>

      {/* Modern Floating Mobile Bottom Dock */}
      <div className="md:hidden fixed bottom-0 inset-x-0 z-40 px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pointer-events-none">
        <nav className="pointer-events-auto mx-auto max-w-md flex items-center justify-around rounded-2xl border border-white/10 bg-[#12121a]/90 p-1.5 backdrop-blur-2xl shadow-[0_12px_40px_rgba(0,0,0,0.8)]">
          {[
            { label: "Home", to: "/", icon: Home },
            { label: "Games", to: "/gaming/all", icon: Gamepad2 },
            { label: "Watch", to: "/watch/all", icon: Film },
            { label: "Read", to: "/read/all", icon: BookOpen },
            { label: "More", to: "/more", icon: Menu },
          ].map((tab) => {
            const Icon = tab.icon;
            return (
              <NavLink
                key={tab.to}
                to={tab.to}
                end={tab.to === "/"}
                className={({ isActive }) =>
                  `flex min-h-[44px] flex-1 flex-col items-center justify-center gap-0.5 rounded-xl px-2 py-1 text-[11px] font-medium transition ${
                    isActive ? "bg-indigo-500/20 text-indigo-300" : "text-zinc-400 hover:text-zinc-200"
                  }`
                }
              >
                <Icon className="h-[18px] w-[18px]" />
                <span>{tab.label}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
};
