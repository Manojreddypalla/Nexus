# Nexus Android Application (`v0.3`)

## Published Android preview

GitHub release: [Nexus v0.3.0 — Android Preview](https://github.com/Manojreddypalla/Nexus/releases/tag/v0.3.0).

Download `Nexus-0.3.0-debug.apk` and `SHA256SUMS` from the release assets. This is the existing development-certificate-signed, debuggable APK, published as a prerelease. Package `com.nexus.app`, version `0.3.0` (code 3), minimum Android API 24, target API 36; source tag `v0.3.0` points to `9c0cd708c346ac7574d4ee6e01c844c0c0d4457b`. Public download bytes and APK signature were verified. No production keystore was generated for this publication, and no automatic release workflow was added.

After installation, enter the Nexus backend base URL and sign in. The current homelab deployment uses `http://192.168.1.96:8088` with **Trusted LAN HTTP Mode**. Both `/health` and `/api/v1/*` must reach the backend through the server's proxy. Updates require compatible signing certificates; moving to a different release signing key requires an installation transition.

## Architecture Overview

Nexus for Android uses **Capacitor** to package the exact React + TypeScript + Vite web application into a native Android WebView shell (`com.nexus.app`).

- **No second backend or mobile database**: Android communicates directly with the user's self-hosted Nexus FastAPI backend over HTTPS (Tailscale Serve or LAN).
- **Dynamic Server URL Configuration**: On first launch, `ServerSetupPage` prompts for the server URL (e.g. `https://nexus-pc.tailnet.ts.net`), verifies `GET /health`, and stores it persistently via `@capacitor/preferences` and `localStorage`.
- **Adaptive Mobile UI**:
  - Phones (`< 768px`): Bottom navigation bar (`Home`, `Games`, `Watch`, `Read`, `More` drawer) + hardware back button support (`@capacitor/app`).
  - Tablets (`768px–1024px`): Compact icon rail.
  - Desktop (`>= 1024px`): Full collapsible sidebar.

## Current Environment Status (Windows 11)

The Capacitor project has been initialized and synced in `frontend/android/`:
- `frontend/capacitor.config.ts` (`appId: "com.nexus.app"`, `appName: "Nexus"`, `webDir: "dist"`)
- `@capacitor/core`, `@capacitor/cli`, `@capacitor/android`, `@capacitor/app`, `@capacitor/preferences`, `@capacitor/network`, `@capacitor/status-bar` installed.

### Required Build Tools

The local debug build has succeeded with the configured toolchain. For a new development machine, install:
1. **JDK 21 (Temurin / Adoptium)** — use the project's supported build toolchain; `build-apk.ps1` can locate an installed Temurin JDK 21 when `JAVA_HOME` is unset.
   - Download: https://adoptium.net/temurin/releases/?version=21
   - Set `JAVA_HOME` to the JDK 21 installation directory (e.g. `C:\Program Files\Eclipse Adoptium\jdk-21...`).
2. **Android Studio** (includes Android SDK, Platform Tools / `adb`, and Build Tools):
   - Download: https://developer.android.com/studio
   - During setup, install **Android SDK Platform 36**, **Android SDK Build-Tools**, and **Android SDK Platform-Tools**.
   - Set environment variables:
     - `ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk`
     - Add `%ANDROID_HOME%\platform-tools` to `PATH`.
3. **Verify installation**:
   ```powershell
   java -version        # should show 21.x
   adb version          # should show Android Debug Bridge
   ```

## Building & Installing the APK

Once JDK 21 and Android Studio / SDK are installed:

```powershell
cd D:\Projects\nexus\frontend
npm run build
npx cap sync android
cd android
.\gradlew.bat assembleDebug
```

The debug APK will be generated at:
`D:\Projects\nexus\frontend\android\app\build\outputs\apk\debug\app-debug.apk`

Install onto an Android device connected via USB debugging or Tailscale/Wi-Fi ADB:
```powershell
adb install -r app\build\outputs\apk\debug\app-debug.apk
```
