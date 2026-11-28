# Nexus Mobile Architecture

## Shared Frontend + Native Shell

```
+---------------------------------------------------+
| Android App (Capacitor WebView: com.nexus.app)    |
|  - React + TypeScript + Tailwind + TanStack Query |
|  - @capacitor/preferences (Server URL)            |
|  - @capacitor/app (Hardware Back Button)          |
|  - Adaptive Layout (Bottom Bar / Rail / Sidebar)  |
+-------------------------+-------------------------+
                          | HTTPS (Tailscale Serve)
                          v
+---------------------------------------------------+
| Nexus Backend (FastAPI + SQLAlchemy + PostgreSQL) |
|  - /api/v1/auth, /library, /games, /watch         |
|  - /api/v1/analytics/dashboard & /overview        |
|  - CORS: capacitor://localhost, *.ts.net          |
+---------------------------------------------------+
```

## Key Files
- `frontend/capacitor.config.ts` — Capacitor configuration (`https` Android scheme, dark status bar).
- `frontend/src/lib/serverConfig.ts` — Server URL normalization, `@capacitor/preferences` persistence, and `resolveApiUrl` / `resolveMediaUrl`.
- `frontend/src/pages/ServerSetupPage.tsx` — First-run connection screen with `/health` verification.
- `frontend/src/components/Layout.tsx` — Responsive layout switching between desktop sidebar, tablet rail, and mobile bottom navigation + drawer.
