import React, { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { Layout } from "./components/Layout";
import { AuthPage } from "./pages/AuthPage";
import { HomePage } from "./pages/HomePage";
import { LibraryPage } from "./pages/LibraryPage";
import { MediaDetailPage } from "./pages/MediaDetailPage";
import { ActivityPage } from "./pages/ActivityPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { CollectionsPage } from "./pages/CollectionsPage";
import { IntegrationsPage } from "./pages/IntegrationsPage";
import { ServerManagementPage } from "./pages/ServerManagementPage";
import { ImportExportPage, SettingsPage } from "./pages/SystemPages";
import { apiFetch, getToken } from "./lib/api";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 15000 } },
});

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
        <Route path="/calendar" element={<AnalyticsPage mode="calendar" />} />

        {/* Gaming */}
        <Route path="/gaming/all" element={<LibraryPage title="All PC Games" mediaType="game" defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/recent" element={<LibraryPage title="Recently Played Games" mediaType="game" defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/playing" element={<LibraryPage title="Currently Playing" mediaType="game" statusFilter="playing" defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/completed" element={<LibraryPage title="Completed Games" mediaType="game" statusFilter="completed" defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/backlog" element={<LibraryPage title="Gaming Backlog" mediaType="game" statusFilter="backlog" defaultMediaTypeForCreate="game" />} />
        <Route path="/gaming/wishlist" element={<LibraryPage title="Wishlist" mediaType="game" statusFilter="wishlist" defaultMediaTypeForCreate="game" />} />

        {/* Watch */}
        <Route path="/watch/movies" element={<LibraryPage title="Movies" mediaType="movie" defaultMediaTypeForCreate="movie" />} />
        <Route path="/watch/shows" element={<LibraryPage title="TV Shows" mediaType="tv_show" defaultMediaTypeForCreate="tv_show" />} />
        <Route path="/watch/anime" element={<LibraryPage title="Anime" mediaType="anime" defaultMediaTypeForCreate="anime" />} />
        <Route path="/watch/continue" element={<LibraryPage title="Continue Watching" statusFilter="watching" defaultMediaTypeForCreate="movie" />} />
        <Route path="/watch/watchlist" element={<LibraryPage title="Watchlist" statusFilter="plan_to_watch" defaultMediaTypeForCreate="movie" />} />

        {/* Read */}
        <Route path="/read/manga" element={<LibraryPage title="Manga" mediaType="manga" defaultMediaTypeForCreate="manga" />} />
        <Route path="/read/comics" element={<LibraryPage title="Comics" mediaType="comic" defaultMediaTypeForCreate="comic" />} />
        <Route path="/read/continue" element={<LibraryPage title="Continue Reading" statusFilter="reading" defaultMediaTypeForCreate="manga" />} />
        <Route path="/read/list" element={<LibraryPage title="Reading List" statusFilter="plan_to_read" defaultMediaTypeForCreate="manga" />} />
        <Route path="/read/completed" element={<LibraryPage title="Completed Series" mediaType="manga" statusFilter="completed" defaultMediaTypeForCreate="manga" />} />

        {/* Personal */}
        <Route path="/personal/favorites" element={<LibraryPage title="Favorites" favoriteOnly />} />
        <Route path="/personal/collections" element={<CollectionsPage />} />
        <Route path="/personal/reviews" element={<LibraryPage title="All Reviewed & Rated" />} />
        <Route path="/personal/recap" element={<AnalyticsPage mode="recap" />} />

        {/* System */}
        <Route path="/system/integrations" element={<IntegrationsPage />} />
        <Route path="/system/servers" element={<ServerManagementPage />} />
        <Route path="/system/import-export" element={<ImportExportPage />} />
        <Route path="/system/settings" element={<SettingsPage onPrefsUpdated={() => refetch()} />} />

        {/* Detail */}
        <Route path="/item/:id" element={<MediaDetailPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
};

export function App() {
  const [authed, setAuthed] = useState(Boolean(getToken()));

  useEffect(() => {
    const onUnauth = () => setAuthed(false);
    window.addEventListener("nexus:unauthorized", onUnauth);
    return () => window.removeEventListener("nexus:unauthorized", onUnauth);
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        {authed ? (
          <AuthenticatedApp onLogout={() => setAuthed(false)} />
        ) : (
          <AuthPage onAuthSuccess={() => setAuthed(true)} />
        )}
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
