# Windows to HP T630 migration — 2026-11-29


## Owner-control follow-up

The active backend and frontend now use `owner-controls-20261129`, built from source commit `c1572f4b483b7c072289d35491ac227ee306ee87`. Release artifacts are in `/home/honey/nexus/releases/owner-controls-20261129`. The preceding paired backup is `/home/honey/nexus/storage/backups/nexus-20261129T121024Z`. Database revision remains `006_library_preferences`; the database and unrelated containers were not restarted.

Repeated Nexus-password prompts were removed from authenticated management actions, server settings, the browser terminal and SMB setup. Account sign-in, host ownership, explicit enablement, operation confirmation, one-use approvals and observed-state verification remain. Availability controls now say **Pause checks** / **Resume checks** and display **Monitoring paused**, with links to actual container/service controls.

Validation: 58 backend tests passed on Windows and inside the deployment image with networking disabled; frontend and both production images built successfully. On the deployed website, settings saved without a second password, the browser terminal connected with the existing session, and Komga was stopped through its container action without re-entering a password. The action audit reported `verified: true`, Docker independently reported `exited` with restart policy `unless-stopped`, and fresh TCP/HTTP requests to port 25600 failed. Komga was intentionally left stopped and its availability monitor remains paused. The earlier availability Pause button only paused checks; it did not block or stop the application. No APK was built or published for this follow-up.

## Repair deployment after migration

The active backend and frontend now use `repair-b4fc605`, built from source commit `b4fc6059929907365c9a3e683aa512860fbbe463`; Alembic is at `006_library_preferences`. Active release source/build artifacts are in `/home/honey/nexus/releases/repair-b4fc605`. The older image/source details below describe the initial migration and are retained for recovery history.

Before this repair, the backup helper created `/home/honey/nexus/storage/backups/nexus-20261129T113833Z`. The private environment retained its database and encryption keys; only `NEXUS_IMAGE_TAG` and `NEXUS_FRONTEND_IMAGE_TAG` changed. PostgreSQL and unrelated containers were not recreated. Prior Nexus image tags remain available. See HANDOFF.md for live performance and functional verification.

## Active installation

Nexus now runs on `192.168.1.96` in `/home/honey/nexus`. Open **http://192.168.1.96:8088** on the home network. The Windows backend is stopped; its PostgreSQL database and migration backups remain as recovery copies. Keep a single active backend so provider refresh tokens and user progress cannot diverge.

The server runs Compose project `nexus`, with `nexus-db-1`, `nexus-backend-1`, and `nexus-frontend-1`. PostgreSQL and the backend have no published host ports. Nginx binds only loopback and the specified LAN address on 8088; Nextcloud retains 8080. All three services use `restart: unless-stopped`.

| Resource | Location |
| --- | --- |
| Live deployment configuration | `/home/honey/nexus/compose.yml` |
| Private deployment secrets | `/home/honey/nexus/.env` (mode 0600) |
| PostgreSQL volume | `nexus_nexus_pgdata` |
| Artwork and backups | `/home/honey/nexus/storage` |
| Source snapshot | `/home/honey/nexus/source` |
| Backup helper | `/home/honey/nexus/operator/backup.sh` |
| APK download directory | `/home/honey/nexus/downloads` |

The source baseline is `9c0cd70`. Backend image: `nexus-backend:9c0cd70`. Frontend image: `nexus-frontend:9c0cd70-migration1`, which adds the exact `/health` Nginx proxy required by Android server setup. The matching Nginx source is included in this repository and in the server source snapshot. [Production Compose template](../deploy/compose.server.yml) matches the deployment layout; it requires the image tags, private keys/passwords, and `NEXUS_LAN_ADDRESS` in the private `.env`.

## How the data moved

1. Verified the SSH host fingerprint against the saved pin, Docker/Compose availability, disk capacity, unused ports, and existing services. There was no previous Nexus deployment or Nexus volume on the server.
2. Built the current Linux images on Windows Docker Desktop and transferred them with a Git source archive over SSH. Verified transfer SHA-256 hashes. No Windows dependency directories or build caches were copied into the deployment.
3. Took a PostgreSQL custom-format backup and restored it into a new Nexus-only database. Copied artwork. Started the rehearsal backend with Uvicorn lifespan disabled, preventing provider sync and homelab workers from running alongside the Windows writers.
4. Verified authenticated APIs, artwork, credential decryption, and Steam/Jellyfin/Komga connectivity. Epic token refresh was deliberately deferred until after cutover.
5. Stopped the Windows Nexus backend, leaving PostgreSQL running. Created a new final dump and artwork archive. Restored the final copy over the disposable rehearsal database, with workers still disabled.
6. Compared sorted row fingerprints and counts for every application table: **all 49 tables matched exactly**. Verified SHA-256 hashes of all four artwork-directory files, including `.gitkeep` (three uploaded images). Alembic legitimately advanced its version record from `003_jellyfin_overhaul` to `005_homelab`; application rows stayed intact.
7. Enabled the server backend's normal workers. Verified Epic authentication, pinned SSH, fresh monitoring samples, and all seven availability checks. Restarted only the Nexus containers and retained their database volume.

The baseline contained 258 library items, 611 books, 619 artwork records, four provider connections, one saved host, and seven monitors. Both user rows, manual playtime adjustments, the metadata override, reading/watch progress, preferences, and histories were retained. Epic reported 114 canonical imported games from 124 owned app records. Provider sync and monitoring can add or update data normally after cutover.

Existing Komga, Kavita, Jellyfin, Nextcloud, Immich, Frigate, Homepage, mounted media disks, and their databases were left in place. No existing application's container or system service was restarted for the migration. No disruptive homelab action or interactive SSH terminal session was tested.

## Credentials and clients

- Preserved the independent `NEXUS_CREDENTIAL_KEY` exactly. All five encrypted provider/host records decrypted successfully on the server.
- Generated a new production JWT signing key and a new strong PostgreSQL password. Existing Nexus password hashes were preserved. Sign in with the existing Nexus username/password; old Windows-issued session tokens are not valid on the server.
- Steam, Jellyfin, Komga, and Epic connection verification succeeded using the migrated credentials. A fresh paired backup was taken after Epic verification so it contains the current tokens.
- The source database already had `management_enabled` and `terminal_enabled` true for HP T630. These existing settings were preserved. This supersedes the older handoff's read-only snapshot; it is not evidence that live management was tested. Stronger SSH credentials or a dedicated key remain recommended before using administration.
- In Android, set the server to `http://192.168.1.96:8088` and enable **Trusted LAN HTTP Mode**. Sign in again. Native Android source/configuration was not changed for deployment.

## HTTPS choice

Tailscale Serve was configured and tested, but TLS handshakes failed with the server diagnostic `your Tailscale account does not support getting TLS certs`. The user selected **LAN access for now**. The newly added Serve route was removed; no Funnel was enabled. The tailnet's existing configuration was otherwise preserved.

For HTTPS later, enable HTTPS Certificates in the Tailscale admin DNS page, inspect existing Serve configuration, then run `sudo tailscale serve --bg 8088`. Verify the certificate and authenticated API before changing Android's URL. The intended hostname is `honey-hp-t630-thin-client.tail8a4785.ts.net`. A configured route alone does not prove HTTPS works.

## Operation and recovery

Run server commands from `/home/honey/nexus`:

```bash
docker compose ps
docker compose logs --tail=100 backend
sh operator/backup.sh
```

The backup helper creates a private `storage/backups/nexus-<UTC timestamp>/` directory containing `database.dump`, `deployment.env`, `compose.yml`, `images.txt`, `artwork.tar.gz`, and `SHA256SUMS`. Keep the entire directory together and off Git. It does not schedule backups, delete older backups, or copy them off-site. For an exact database/artwork maintenance snapshot, stop the Nexus backend while backing up, then start it again. Never use `docker compose down -v` or remove the PostgreSQL volume.

The verified initial post-cutover backup is `/home/honey/nexus/storage/backups/nexus-20261128T195444Z` (UTC filename; November 29 in Asia/Calcutta). An identical checksum-verified recovery copy is under `D:/Projects/nexus/storage/backups/migration-20261129/production-backup`. Final pre-cutover source dump, source `.env`, artwork archive, and manifests are in the parent migration directory.

The newer complete deployment backup, including the final Compose configuration and image list, is `/home/honey/nexus/storage/backups/nexus-20261128T200312Z`. Its checksum-verified PC copy is `D:/Projects/nexus/storage/backups/migration-20261129/production-backup-current`. The custom PostgreSQL dump also passed archive-list validation.

If rolling back after server-side writes or Epic refresh, first stop the server backend and take a fresh paired server backup. Restore that latest database/artwork and matching credential key to Windows before restarting its backend. Restarting the old source database directly can lose progress or reuse stale refresh tokens. Keep the server backend stopped while Windows is active.

## Verification limits

Backend suite: 40 tests passed. Production web and Docker builds passed. Nginx syntax, `/health` JSON, Android origin preflights, authenticated API requests, Komga cover proxy, uploaded images, credential decryption, provider tests, monitoring updates, and database restore integrity passed. A Nexus-only restart was exercised. A full machine reboot and physical-phone installation/login were not performed in this migration.

The merged Android app was built with `frontend/build-apk.ps1 -BuildType debug`. APK package `com.nexus.app`, version `0.3.0` (code 3), minimum Android API 24, target API 36. APK signing verification passed with the local Android debug certificate. Native Android source/configuration remained unchanged. This is an installable debug build, not a store release.

Download on the LAN: http://192.168.1.96:8088/downloads/Nexus-0.3.0-debug.apk. The APK is 4,752,602 bytes; SHA-256 `4fe836777906de6502b5e5c849a85cbeda354293162676d266e1686dc75a1863`. The HTTP download's bytes matched the signed local APK. The APK directory is a separate read-only frontend bind mount; deployment secrets and backups are outside the web root.
