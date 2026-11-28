export function formatHours(seconds?: number | null): string {
  if (!seconds || seconds <= 0) return "0h";
  const hours = seconds / 3600;
  if (hours < 1) {
    const mins = Math.max(1, Math.round(seconds / 60));
    return `${mins}m`;
  }
  return `${hours >= 10 ? Math.round(hours) : hours.toFixed(1)}h`;
}

export function formatDurationFull(seconds?: number | null): string {
  if (!seconds || seconds <= 0) return "0m";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (h === 0) return `${m}m`;
  const hFormatted = h.toLocaleString();
  return m > 0 ? `${hFormatted}h ${m}m` : `${hFormatted}h`;
}

export function formatDate(iso?: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  } catch {
    return iso;
  }
}

const PALETTES = [
  ["#312e81", "#09090b"],
  ["#7c2d12", "#09090b"],
  ["#064e3b", "#09090b"],
  ["#581c87", "#09090b"],
  ["#1e3a8a", "#09090b"],
  ["#881337", "#09090b"],
  ["#134e4a", "#09090b"],
];

export function getCoverGradient(title: string): string {
  let hash = 0;
  for (let i = 0; i < title.length; i++) {
    hash = title.charCodeAt(i) + ((hash << 5) - hash);
  }
  const [c1, c2] = PALETTES[Math.abs(hash) % PALETTES.length];
  return `linear-gradient(155deg, ${c1} 0%, ${c2} 100%)`;
}

export function mediaTypeLabel(mt: string): string {
  const map: Record<string, string> = {
    game: "Game",
    movie: "Movie",
    tv_show: "TV Show",
    anime: "Anime",
    manga: "Manga",
    comic: "Comic",
  };
  return map[mt] || mt;
}

/** Human-readable label for a library item status value. */
export function statusLabel(s: string, mediaType?: string, playtimeSeconds = 0): string {
  if (s === "unspecified") {
    return mediaType === "game" && playtimeSeconds > 0 ? "Previously Played" : "Unspecified";
  }
  const map: Record<string, string> = {
    not_played: "Not Played",
    not_started: "Not Started",
    playing: "Playing",
    replaying: "Replaying",
    completed: "Completed",
    "100_completed": "100% Completed",
    on_hold: "On Hold",
    dropped: "Dropped",
    backlog: "Backlog",
    wishlist: "Wishlist",
    watching: "Watching",
    plan_to_watch: "Plan to Watch",
    watched: "Watched",
    reading: "Reading",
    plan_to_read: "Plan to Read",
    completed_reading: "Completed",
  };
  return map[s] || s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
