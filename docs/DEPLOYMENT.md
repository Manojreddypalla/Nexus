# Nexus Docker deployment and Windows-to-Linux migration

## Current HP T630 deployment

The migration completed on 2026-11-29. Use `http://192.168.1.96:8088` on the LAN. The Windows backend is stopped. The [migration record](SERVER_MIGRATION_2026-11-29.md) contains the live layout, image tags, tested backups, Android setup, HTTPS deferral, and rollback procedure. Use [deploy/compose.server.yml](../deploy/compose.server.yml) for this image-based layout; it publishes only the frontend and keeps database/backend ports internal. [deploy/backup.sh](../deploy/backup.sh) is the private paired-backup helper.

## Runtime and private access

Nexus runs as three containers: PostgreSQL 16, the FastAPI backend (including provider sync and homelab workers), and Nginx serving the shared web application. There is no extra container per feature, no GPU/Wine/official Epic launcher requirement, and no Docker socket mount.

The backend and PostgreSQL host ports bind to 127.0.0.1. The frontend also defaults to 127.0.0.1:8080. Use Tailscale Serve for private HTTPS as described in [TAILSCALE.md](TAILSCALE.md); do not use Funnel or publish database/SSH/Docker control ports. `NEXUS_BIND_ADDRESS` can be set to a deliberate private interface. If running inside Docker, `127.0.0.1` in a provider/SSH configuration refers to that container, not the host. Configure actual LAN/Tailscale addresses.

Nginx and the development Vite proxy forward WebSocket upgrades. Nginx disables response buffering for authenticated log streams and permits the terminal idle timeout. Android connects to this same HTTP API; it does not run SSH or Legendary.

## Persistent data and encryption

- `nexus_pgdata` contains PostgreSQL: library, personal edits, activity, encrypted provider tokens, encrypted SSH credentials, monitoring history and audits.
- `./storage` contains artwork and operator backups. Keep it with the database.
- Root `.env` contains deployment settings and the independent `NEXUS_CREDENTIAL_KEY`. Keep a private backup alongside the matching database backup. Never commit it.
- Preserve `NEXUS_CREDENTIAL_KEY` exactly when moving hosts. Changing it without decrypting/re-encrypting stored credentials makes them unreadable. Preserve `NEXUS_SECRET_KEY` for existing Nexus sessions; deliberately rotating that JWT key logs clients out while the independent credential key keeps provider/SSH credentials readable.
- Legendary does not write an account session file; tokens are encrypted in PostgreSQL. The image includes its GPL notice/license and the isolated worker source. See [third-party notices](THIRD_PARTY_NOTICES.md).

The Windows dev process previously used the default development JWT secret and its derived encryption key, which differed from root `.env`. During this work, the three existing provider credentials were verified, re-encrypted under a newly generated independent credential key, and preserved. Local browser sessions still use the existing dev JWT secret. Production must use a strong `NEXUS_SECRET_KEY` in root `.env` and require a fresh Nexus login. Do not copy the public development JWT secret into production.

## Migration procedure

Use a maintenance window so there are no writes during the final backup/copy. Do not stop or delete the PostgreSQL volume. Do not use `docker compose down -v`.

1. Stop only Nexus application writers (`docker compose stop backend frontend`, or the local dev processes when those are in use). Leave PostgreSQL running.
2. Create a PostgreSQL custom-format dump inside the database container, then copy it out. This avoids binary redirection corruption in older Windows PowerShell:

   ```powershell
   docker compose exec -T db pg_dump -U nexus -d nexus -Fc -f /tmp/nexus-migration.dump
   docker compose cp db:/tmp/nexus-migration.dump ./storage/backups/nexus-migration.dump
   ```

   Use the configured database/user names if different. Keep the dump private. Restore-test the dump before relying on it.
3. Securely copy the application source, matching root `.env`, and entire `storage` directory to the Linux server. Do not copy Windows node_modules, Python virtual environments or native build caches. Keep `.env` access restricted to the deployment owner. Set local filesystem ownership so containers can write artwork/backups.
4. On the Linux server, install Docker Engine/Compose using the distribution-supported procedure. Validate the configuration with `docker compose config --quiet`; do not print the expanded config into shared logs because it contains secrets.
5. Start only the target database: `docker compose up -d db`. Restore into a **new empty target database/volume**, not over existing live data. If the target already contains data, reconcile the migration explicitly before continuing.

   ```bash
   docker compose cp ./storage/backups/nexus-migration.dump db:/tmp/nexus-migration.dump
   docker compose exec -T db pg_restore -U nexus -d nexus --no-owner --no-privileges /tmp/nexus-migration.dump
   ```

6. Build/start the application with `docker compose up -d --build backend frontend`. Backend startup runs additive Alembic upgrades through `005_homelab` before starting Uvicorn. Retain the same Compose project/volume when upgrading an existing install.
7. Verify health, sign in, compare library/book counts, check existing artwork, test each provider and the encrypted SSH connection. Verify availability/history timestamps and background sync. A changed SSH host key must be investigated and explicitly trusted rather than bypassed.
8. Configure private Tailscale Serve access, then verify the Android app against the same URL. Keep the old Windows backup until the Linux deployment and device checks pass.

## Initial administration gate

Newly added servers start with read-only monitoring, management and terminal disabled. The migrated HP T630 retains its owner-enabled management and terminal settings, as recorded in the migration report. Before enabling remote administration, replace the previously shared weak SSH password or configure a dedicated SSH key. Verify its host fingerprint out of band. Give the account only required Docker/read permissions and narrowly scoped `sudo -n systemctl` rules for explicitly approved services. Nexus does not install sudo rules or modify SSH/Samba/storage configuration.

Container/Compose/service controls use the signed-in owner session, explicit confirmation and one-use approval; no repeated Nexus password is required. Critical connectivity services are protected. No delete/prune/volume-removal or automatic recovery operation is provided. Do not test disruptive controls on live services without owner confirmation.

## Validation performed here

Both images built on Docker Desktop using Linux containers. Backend tests passed on Windows and in the Python 3.13 Linux image. Alembic passed on an empty SQLite database and on a network-isolated PostgreSQL 16 restore of the actual pre-change backup; all 147 pre-import library items and 611 books survived and revision reached `005_homelab`. Those initial checks verified the migration path. The later completed HP T630 rollout and Nexus-only restart are recorded in the migration report; no existing application's container or service was restarted for it.
