# Nexus Desktop Companion (Future Phase 4)

The Windows Desktop Companion will run in the Windows system tray, monitor running game executables via `psutil`, detect idle periods, buffer offline sessions, and report completed sessions to the Nexus backend API (`POST /api/v1/games/{item_id}/sessions`).

## Planned Capabilities
- Process monitoring with `psutil`
- Executable-to-library matching via `GameInstallations.executable_path`
- Idle detection via `GetLastInputInfo`
- System tray integration (`pystray`)
- Offline queue with automatic retry on server reconnect
- Optional game launching via local protocol handler

## Note
The remote Linux Nexus server never attempts to launch Windows executables directly.
