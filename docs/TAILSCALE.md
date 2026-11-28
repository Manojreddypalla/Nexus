# Nexus Private Access with Tailscale Serve (HTTPS)

Current deployment (2026-11-29): the user chose LAN access at `http://192.168.1.96:8088`. The attempted Serve route was removed after the tailnet reported that TLS certificates were unavailable. Enable HTTPS Certificates in the Tailscale admin DNS page before retrying. Then inspect existing Serve routes and use port **8088** for this server; 8080 belongs to Nextcloud. See [migration record](SERVER_MIGRATION_2026-11-29.md).

## Overview

Nexus is designed for **private single-user access** without exposing ports to the public internet. **Tailscale Serve** provides automatic HTTPS certificates (`https://<machine-name>.<tailnet>.ts.net`) accessible from both your PC and your Android phone (with the Tailscale Android app connected).

## Setup Steps

1. **Install & Authenticate Tailscale** on your Windows host / home server and your Android phone using the same Tailscale account.
2. **Start Nexus** (Docker Compose exposes the Nginx frontend on port `8080`, which proxies `/api/` to the FastAPI backend on `8000`):
   ```powershell
   docker compose up -d --build
   ```
3. **Enable Tailscale Serve** over HTTPS:
   ```powershell
   tailscale serve --bg 8080
   ```
   Verify active serve config:
   ```powershell
   tailscale serve status
   ```
4. **Access Nexus**:
   - **Web**: Open `https://<machine-name>.<tailnet>.ts.net` in any browser on your tailnet.
   - **Android APK**: Enter `https://<machine-name>.<tailnet>.ts.net` on the **Connect to Nexus Server** screen.

## Security Notes
- Do **not** use `tailscale funnel` (which exposes the service publicly). Use `tailscale serve` so access remains restricted to your private tailnet.
- Nexus backend CORS allows `https://*.ts.net` and `capacitor://localhost` / `https://localhost`.
