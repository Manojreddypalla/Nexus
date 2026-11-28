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
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (h === 0) return `${m}m`;
  return m > 0 ? `${h}h ${m}m` : `${h}h`;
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
