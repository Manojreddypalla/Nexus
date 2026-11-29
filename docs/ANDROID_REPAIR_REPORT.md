# Android and responsive library verification

Updated: 2026-11-29.

Nexus Android packages the shared React application. These repairs preserve native authentication persistence, configured server URLs, trusted LAN HTTP support, offline indicators and the existing Android scheme. No APK was built, installed or published.

## Implemented behavior

- Small Cards use three columns on phones, Medium uses two, and Large uses one. Tablet/desktop breakpoints retain distinct densities. Titles, cover padding, badges and spacing follow the selected size.
- Artwork loads lazily with asynchronous decoding and a gradient fallback. Touch controls stop card navigation, and long-press menus stay within the viewport.
- Account preferences preserve the Gaming sort, view and size across detail/back, refresh and another client. Saved choices take precedence over route defaults.
- Favorites update immediately and restore their prior state if saving fails or the device is offline. Gaming, Watch and Read have separate Favorites destinations, with the combined page retained.
- Custom ordering offers tap controls and a single-column arrangement view on phones. Desktop drag-and-drop is supplementary. The saved order survives other sorts and new imports.
- Paused/offline preference loading does not block library queries. An offline Samba options request shows a reconnect message.

## Verification

- Production TypeScript/Vite build passed after integration.
- Headless Edge checks passed at 320, 360, 390, 768 and 1280 pixels across all three sizes, without horizontal page overflow or JavaScript errors.
- Browser checks covered detail/back, full reload, server-saved settings in a fresh context, custom movement, category filtering, lazy artwork, immediate favorite feedback before a held save, failed-save rollback and the favicon.
- Terminal text regression checks preserve command output between real OSC shell-integration markers. Updated frontend output was also verified against the actual server backend.
- Backend validation, live infrastructure evidence and upgrade requirements are in HANDOFF.md; API details are in API_CONTRACT.md.

## Limits

Responsive browser checks do not establish physical Android or emulator behavior. Native hardware Back dismissal of existing sheets/modals was observed as a separate pre-existing navigation limitation during source inspection. Existing installed APKs retain their bundled assets until rebuilt; the website/backend are deployed, while Android UI delivery remains source only.
