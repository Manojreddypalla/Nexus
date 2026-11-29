# Android Library Repair & Compatibility Report

Updated: 2026-11-29  
Branch: `codex/android-library-fixes`  
Worktree: `D:\Projects\nexus-android`

## 1. Changed Files (Owned Scope)

1. **`frontend/src/pages/LibraryPage.tsx`** (minimal sizing/layout diff only)
   - Updated `gridCols` so **Small**, **Medium**, and **Large** card sizes are visibly distinct below the `sm` (640px) phone breakpoint while preserving tablet/desktop columns:
     - `small`: `grid-cols-3 sm:grid-cols-4 md:grid-cols-6 lg:grid-cols-7 gap-2.5 sm:gap-3`
     - `medium`: `grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3 sm:gap-4`
     - `large`: `grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4`
   - Applied `grid ${gridCols}` consistently to both the loading skeleton grid and the populated items grid.
   - Added `min-w-0` to each grid item wrapper (`<div key={item.id} className="relative min-w-0">`) to prevent CSS Grid track blowout / horizontal overflow on narrow phones.
   - Adjusted `selectMode` checkbox positioning on small cards (`left-1.5 top-1.5 sm:left-2 sm:top-2`) with `touch-manipulation`.

2. **`frontend/src/components/MediaCard.tsx`**
   - Destructured and applied `cardSize = "medium"` (previously accepted in `MediaCardProps` but unused) across cover padding, badge visibility/sizing, fallback title typography, footer padding, and title clamping (`line-clamp-2` instead of single-line `truncate` for readable titles on 3-column phone cards).
   - Replaced CSS `backgroundImage` cover artwork with `<img loading="lazy" decoding="async" onError={...} />` over the gradient fallback backdrop in both grid and list/compact modes, so broken/missing artwork falls back cleanly to the title/icon gradient card.
   - Sized touch-friendly favorite buttons (`h-7 w-7` small, `h-8 w-8` medium, `h-9 w-9` large, `h-8 w-8` list/compact) with `touch-manipulation`, `aria-label`, and `e.stopPropagation()`.
   - Added `min-w-0` on card root and footer/overlay badges so long titles or `"Playtime unavailable"` labels truncate cleanly without horizontal overflow.
   - Clamped context menu coordinates to `window.innerWidth - 200` / `window.innerHeight - 220` so long-press context menus stay on-screen on phones.

## 2. Preserved Android Behavior

Verified intact (no changes made to native config or auth/network layers):
- Native token persistence (`localStorage` + `@capacitor/preferences` in `frontend/src/lib/api.ts`).
- Server URL & trusted LAN HTTP config (`frontend/src/lib/serverConfig.ts`, `usesCleartextTraffic="true"` in `frontend/android/app/src/main/AndroidManifest.xml`).
- `capacitor.config.ts` `server.androidScheme: "http"`.
- Offline/unreachable banner and `networkMode: "offlineFirst"` (`frontend/src/components/Layout.tsx`, `frontend/src/App.tsx`).

## 3. Observed Android Navigation / Interaction Notes

- **Hardware Back button (`Layout.tsx`)**: `CapApp.addListener("backButton", ...)` closes `CommandPalette` when `paletteOpen` is true, otherwise calls `navigate(-1)` if `canGoBack`, else `CapApp.exitApp()`.
  - **Observed limitation**: When a `NexusSelect` mobile bottom sheet (used for Game Source, Sort, Card Size) or the `LibraryPage` `Add Item` modal is open, pressing the Android hardware Back button navigates `-1` instead of dismissing the open sheet/modal. Not modified here to keep `Layout.tsx` and `NexusSelect.tsx` untouched; recommended for a follow-up if desired.

## 4. Android Compatibility Audit for Codex's Shared Features

- **Persisted sort / view / card-size preferences**:
  - `localStorage` provides synchronous initial state (preventing layout flash on mount), though Android WebView can evict `localStorage` under storage pressure. If mirrored to backend `/system/preferences` or `@capacitor/preferences`, hydrate asynchronously without overwriting interactions made before hydration completes.
  - Scope or respect route defaults (`defaultSortBy="last_played"` on `/gaming/recent`) so persisting sort doesn't override specialized views unintentionally.
  - Keep local `cardSize`/`viewMode` switching functional when offline.
- **Immediate optimistic favorites**:
  - Update all matching `["library", ...]` React Query caches immediately via `setQueriesData` (and `["item", id]` if cached), snapshot for rollback on failure, and avoid leaving a false favorited state when offline (`navigator.onLine === false` or network error).
  - `MediaCard.tsx` already guards the heart button with `e.stopPropagation()` and `touch-manipulation`.
- **Custom game sort with touch-accessible move controls**:
  - **Do not rely solely on HTML5 Drag-and-Drop (`draggable` / `onDragStart` / `onDrop`)**—it does not work reliably in Android WebView touchscreens.
  - Provide explicit tap controls (Move Up / Move Down / Move to Position) with `>= 36px` touch targets and `e.stopPropagation()` so taps do not trigger card navigation.
  - In `small` card mode on 320px–390px phones (`grid-cols-3`, ~89–112px card width), avoid crowding the cover with extra overlay buttons; place reorder controls in a dedicated reorder bar/footer or switch to a single-column reorder list while Custom sort reorder mode is active.

## 5. Checks Run & Limitations

- **TypeScript & Frontend Production Build**:
  - Ran `tsc.cmd --noEmit` and `vite.cmd build --configLoader runner --outDir <scratch>/dist` on the final edited code: **passed** (`2093 modules transformed`, built in `4.90s`, exit code `0`).
  - Note: Direct `npm run build` in the worktree hit Windows sandbox `EPERM` when Vite wrote to `node_modules\.vite-temp` and `dist\assets`; running `tsc.cmd --noEmit` + `vite.cmd build --configLoader runner` to a writable scratch `outDir` verified the exact production bundle without modifying `vite.config.ts`.
- **Browser / Device Validation**:
  - Attempted headless Playwright + Edge validation across `320px`, `360px`, `390px`, `768px`, and `1280px` viewports, but browser subprocess launch hung inside the Windows sandbox (`task-123` terminated). Live browser rendering and physical Android / emulator testing were **not** completed in this session.
  - No APK was built, installed, or delivered.
