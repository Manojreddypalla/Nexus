# Nexus Android Application (`v0.3`)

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

### Required Tools Not Yet Installed on This Machine

To compile a signed/debug `.apk` locally or deploy via USB/Wi-Fi ADB, install:
1. **JDK 21 (Temurin / Adoptium)** — Android Gradle Plugin 8.x requires JDK 17 or 21 (Java 25 is currently installed on this machine and is too new for Gradle/AGP 8.x).
   - Download: https://adoptium.net/temurin/releases/?version=21
   - Set `JAVA_HOME` to the JDK 21 installation directory (e.g. `C:\Program Files\Eclipse Adoptium\jdk-21...`).
2. **Android Studio** (includes Android SDK, Platform Tools / `adb`, and Build Tools):
   - Download: https://developer.android.com/studio
   - During setup, install **Android SDK Platform 34/35**, **Android SDK Build-Tools**, and **Android SDK Platform-Tools**.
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
