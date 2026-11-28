# Nexus documentation

All project guides are maintained in this directory. Start with the [project README](../README.md) for an overview and quick start. The API contract and integration handoff describe implemented behavior; verification reports retain their dated observations.

For a visual tour of the dashboard, libraries, analytics, and homelab interface, see the [screenshot gallery](../README.md#screenshots).

## Use and operate

1. [Project README](../README.md): prerequisites, ports, development environment and verification commands.
2. [Home Server web guide](HOMELAB_WEB_GUIDE.md): eleven pages, SSH trust, management confirmations, logs and historical data.
3. [Deployment and migration](DEPLOYMENT.md): persistence, backup/restore, encryption keys and Windows-to-Linux procedure.
4. [Tailscale access](TAILSCALE.md): private access from browsers and Android.
5. [Android](ANDROID.md): application setup/build notes; current device verification is tracked in the handoff.
6. [HP T630 migration record](SERVER_MIGRATION_2026-11-29.md): current server address, Docker layout, verified data/credentials, paired backups, Android APK and recovery.

## Extend and integrate

- [Shared API contract](API_CONTRACT.md): endpoint shapes, authentication, nullable values, approvals and streaming.
- [Current handoff](HANDOFF.md): integrated state and validation requirements.
- [Engineering guide](ENGINEERING.md): aggregate flushing, metadata preservation and troubleshooting invariants.
- [Architecture](ARCHITECTURE.md), [database](DATABASE.md), [decisions](DECISIONS.md) and [integration background](INTEGRATIONS.md).

## Reference guides

- [API overview](API.md): REST resource groups and examples; use the API contract and running OpenAPI for exact current behavior.
- [Technology stack](TECH_STACK.md): languages, frameworks, dependencies, and storage components.
- [Analytics](ANALYTICS.md): activity provenance, durations, and statistics.
- [Mobile architecture](MOBILE_ARCHITECTURE.md): shared application and Android integration.
- [Third-party notices](THIRD_PARTY_NOTICES.md): dependency licenses and redistribution notices.

## Evidence and limits

- [Epic/homelab report](EPIC_HOMELAB_REPORT.md): dated real-account/server results, tested versus untested capabilities and resource measurements.
- [Komga/statistics report](KOMGA_STATISTICS_REPORT.md): artwork, progress and analytics verification.
- [Development log](DEVELOPMENT_LOG.md), [known issues](ISSUES.md) and [roadmap](ROADMAP.md).

Do not copy private environment files, tokens, SSH keys, database dumps, signing keys or diagnostic snapshots into documentation. Verification counts are dated observations, not promises of current inventory or uninterrupted uptime.
