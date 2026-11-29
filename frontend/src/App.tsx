import React, { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useParams } from "react-router-dom";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { Layout } from "./components/Layout";
import { AuthPage } from "./pages/AuthPage";
import { LibraryPage } from "./pages/LibraryPage";
import { apiFetch, getToken, loadPersistedToken } from "./lib/api";
import { getServerUrlSync, isNativeApp, loadServerUrl } from "./lib/serverConfig";
import { ServerSetupPage } from "./pages/ServerSetupPage";

const HomePage = React.lazy(() => import("./pages/HomePage").then(module => ({ default: module.HomePage })));
const MediaDetailPage = React.lazy(() => import("./pages/MediaDetailPage").then(module => ({ default: module.MediaDetailPage })));
const ActivityPage = React.lazy(() => import("./pages/ActivityPage").then(module => ({ default: module.ActivityPage })));
const AnalyticsPage = React.lazy(() => import("./pages/AnalyticsPage").then(module => ({ default: module.AnalyticsPage })));
const CalendarPage = React.lazy(() => import("./pages/CalendarPage").then(module => ({ default: module.CalendarPage })));
const CollectionsPage = React.lazy(() => import("./pages/CollectionsPage").then(module => ({ default: module.CollectionsPage })));
const IntegrationsPage = React.lazy(() => import("./pages/IntegrationsPage").then(module => ({ default: module.IntegrationsPage })));
const ServerManagementPage = React.lazy(() => import("./pages/ServerManagementPage").then(module => ({ default: module.ServerManagementPage })));
const ImportExportPage = React.lazy(() => import("./pages/SystemPages").then(module => ({ default: module.ImportExportPage })));
const SettingsPage = React.lazy(() => import("./pages/SystemPages").then(module => ({ default: module.SettingsPage })));
const AllBooksPage = React.lazy(() => import("./pages/ReadPages").then(module => ({ default: module.AllBooksPage })));
const ContinueReadingPage = React.lazy(() => import("./pages/ReadPages").then(module => ({ default: module.ContinueReadingPage })));
const DynamicJellyfinLibraryPage = React.lazy(() => import("./pages/WatchPages").then(module => ({ default: module.DynamicJellyfinLibraryPage })));
const NowWatchingPage = React.lazy(() => import("./pages/WatchPages").then(module => ({ default: module.NowWatchingPage })));
const RecentlyAddedPage = React.lazy(() => import("./pages/WatchPages").then(module => ({ default: module.RecentlyAddedPage })));
const RecentlyWatchedPage = React.lazy(() => import("./pages/WatchPages").then(module => ({ default: module.RecentlyWatchedPage })));
const WatchAllMediaPage = React.lazy(() => import("./pages/WatchPages").then(module => ({ default: module.WatchAllMediaPage })));
const WatchQueuePage = React.lazy(() => import("./pages/WatchPages").then(module => ({ default: module.WatchQueuePage })));
const MorePage = React.lazy(() => import("./pages/MorePage").then(module => ({ default: module.MorePage })));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 15000,
      networkMode: "offlineFirst",
    },
  },
});
const HomelabPage = React.lazy(() => import("./features/homelab/HomelabPage").then(module => ({ default: module.HomelabPage })));

const DynamicReadLibraryRoute: React.FC<{ defaultType: string }> = ({ defaultType }) => {
  const { libId } = useParams<{ libId: string }>();
  const { data: libs } = useQuery({
    queryKey: ["provider-libraries", "komga"],
    queryFn: () => apiFetch<any[]>("/providers/libraries?provider_type=komga"),
  });
  const lib = (libs || []).find((l) => l.id === libId);
  return (
    <LibraryPage
      title={lib?.display_name || "Library"}
      providerLibraryId={libId}
      defaultMediaTypeForCreate={defaultType}
    />
  );
};

const AuthenticatedApp: React.FC<{ onLogout: () => void }> = ({ onLogout }) => {
  const { data: prefs, refetch } = useQuery({
    queryKey: ["preferences"],
    queryFn: () => apiFetch<any>("/system/preferences"),
  });

  useEffect(() => {
    if (prefs?.accent_color) {
      document.documentElement.style.setProperty("--nexus-accent", prefs.accent_color);
    }
  }, [prefs?.accent_color]);

  return (
    <Routes>
      <Route element={<Layout appName={prefs?.app_name || "Nexus"} onLogout={onLogout} />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/activity" element={<ActivityPage />} />
        <Route path="/statistics" element={<AnalyticsPage mode="statistics" />} />
        <Route path="/calendar" element={<CalendarPage />} />

        {/* Gaming */}
        <Route path="/gaming/all" element={<LibraryPage title="All PC Games" mediaType="game" defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/favorites" element={<LibraryPage title="Favorite Games" mediaType="game" favoriteOnly defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/recent" element={<LibraryPage title="Recently Played Games" mediaType="game" playedOnly defaultSortBy="last_played" defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/playing" element={<LibraryPage title="Currently Playing" mediaType="game" statusFilter="playing" defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/completed" element={<LibraryPage title="Completed Games" mediaType="game" statusFilter="completed" defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/backlog" element={<LibraryPage title="Gaming Backlog" mediaType="game" statusFilter="backlog" defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/wishlist" element={<LibraryPage title="Wishlist" mediaType="game" statusFilter="wishlist" defaultMediaTypeForCreate="game" />} />

        {/* Watch */}
        <Route path="/watch/all" element={<WatchAllMediaPage title="All Watch Media" />} />
        <Route path="/watch/favorites" element={<WatchAllMediaPage title="Favorite Movies & Shows" fixedFavorite />} />
        <Route path="/watch/continue" element={<WatchQueuePage mode="continue" />} />
        <Route path="/watch/next-up" element={<WatchQueuePage mode="next_up" />} />
        <Route path="/watch/now" element={<NowWatchingPage />} />
        <Route path="/watch/recent" element={<RecentlyWatchedPage />} />
        <Route path="/watch/watched" element={<WatchAllMediaPage title="Watched Media" fixedWatchedStatus="watched" />} />
        <Route path="/watch/unwatched" element={<WatchAllMediaPage title="Unwatched Media" fixedWatchedStatus="unwatched" />} />
        <Route path="/watch/added" element={<RecentlyAddedPage />} />
        <Route path="/watch/watchlist" element={<WatchAllMediaPage title="Watchlist" fixedWatchlist />} />
        <Route path="/watch/library/:libId" element={<DynamicJellyfinLibraryPage />} />

        {/* Read */}
        <Route path="/read/all" element={<AllBooksPage title="All Books" category="all" />} />
        <Route path="/read/favorites" element={<AllBooksPage title="Favorite Books" fixedFavorite />} />
        <Route path="/read/continue" element={<ContinueReadingPage />} />
        <Route path="/read/recent" element={<AllBooksPage title="Recently Read" category="recent" />} />
        <Route path="/read/reading" element={<AllBooksPage title="Currently Reading" category="reading" />} />
        <Route path="/read/completed" element={<AllBooksPage title="Completed Series" category="completed" />} />
        <Route path="/read/unread" element={<AllBooksPage title="Unread Series" category="unread" />} />
        <Route path="/read/added" element={<AllBooksPage title="Recently Added" category="added" />} />
        <Route path="/read/list" element={<AllBooksPage title="Reading List" category="plan_to_read" />} />
        <Route path="/read/library/:libId" element={<Navigate to="/read/all" replace />} />

        {/* Personal */}
        <Route path="/personal/favorites" element={<LibraryPage title="Favorites" favoriteOnly />} />
        <Route path="/personal/collections" element={<CollectionsPage />} />
        <Route path="/personal/reviews" element={<LibraryPage title="All Reviewed & Rated" />} />
        <Route path="/personal/recap" element={<AnalyticsPage mode="recap" />} />

        {/* System */}
        <Route path="/system/integrations" element={<IntegrationsPage />} />
        <Route path="/homelab/:section" element={<React.Suspense fallback={<div role="status" className="p-6 text-sm text-zinc-400">Loading Home Server…</div>}><HomelabPage /></React.Suspense>} />
        <Route path="/homelab" element={<Navigate to="/homelab/overview" replace />} />
        <Route path="/system/servers" element={isNativeApp() ? <ServerManagementPage /> : <Navigate to="/homelab/overview" replace />} />
        <Route path="/system/servers/shortcuts" element={<ServerManagementPage />} />
        <Route path="/system/import-export" element={<ImportExportPage />} />
        <Route path="/system/settings" element={<SettingsPage onPrefsUpdated={() => refetch()} />} />

        {/* Detail & Mobile Hub */}
        <Route path="/more" element={<MorePage onLogout={onLogout} />} />
        <Route path="/item/:id" element={<MediaDetailPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
};

export function App() {
  const [authed, setAuthed] = useState(Boolean(getToken()));
  const [nativeChecked, setNativeChecked] = useState(!isNativeApp());
  const [serverUrl, setServerUrl] = useState<string>(() => getServerUrlSync());

  useEffect(() => {
    const onUnauth = () => { queryClient.clear(); setAuthed(false); };
    const onServerChange = () => { queryClient.clear(); setServerUrl(getServerUrlSync()); };
    window.addEventListener("nexus:unauthorized", onUnauth);
    window.addEventListener("nexus:server-url-changed", onServerChange);
    return () => {
      window.removeEventListener("nexus:unauthorized", onUnauth);
      window.removeEventListener("nexus:server-url-changed", onServerChange);
    };
  }, []);

  useEffect(() => {
    if (!isNativeApp()) return;
    Promise.all([loadServerUrl(), loadPersistedToken()]).then(([loadedUrl, loadedToken]) => {
      setServerUrl(loadedUrl);
      if (loadedToken) setAuthed(true);
      setNativeChecked(true);
    });
  }, []);

  if (!nativeChecked) {
    return <div className="min-h-screen bg-[#09090b]" />;
  }

  if (isNativeApp() && !serverUrl) {
    return (
      <QueryClientProvider client={queryClient}>
        <ServerSetupPage onConnected={() => setServerUrl(getServerUrlSync())} />
      </QueryClientProvider>
    );
  }

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        {authed ? (
          <AuthenticatedApp onLogout={() => { queryClient.clear(); setAuthed(false); }} />
        ) : (
          <AuthPage onAuthSuccess={() => setAuthed(true)} />
        )}
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
