# Nexus documentation

Use the current API contract and handoff for the implemented interface. Older architecture notes describe earlier releases.

## Use and operate

1. [Project README](../README.md): prerequisites, ports, development environment and verification commands.
2. [Home Server web guide](HOMELAB_WEB_GUIDE.md): eleven pages, SSH trust, management confirmations, logs and historical data.
3. [Deployment and migration](../DEPLOYMENT.md): persistence, backup/restore, encryption keys and Windows-to-Linux procedure.
4. [Tailscale access](../TAILSCALE.md): private access from browsers and Android.
5. [Android](../ANDROID.md): application setup/build notes; current device verification is tracked in the handoff.

## Extend and integrate

- [Shared API contract](../API_CONTRACT.md): endpoint shapes, authentication, nullable values, approvals and streaming.
- [Current handoff](../HANDOFF.md): ownership, integrated state and validation requirements.
- [Engineering guide](../AGENT.md): aggregate flushing, metadata preservation and troubleshooting invariants.
- [Architecture](../ARCHITECTURE.md), [database](../DATABASE.md), [decisions](../DECISIONS.md) and [integration background](../INTEGRATIONS.md).

## Evidence and limits

- [Epic/homelab report](EPIC_HOMELAB_REPORT.md): dated real-account/server results, tested versus untested capabilities and resource measurements.
- [Komga/statistics report](KOMGA_STATISTICS_REPORT.md): artwork, progress and analytics verification.
- [Development log](../DEVELOPMENT_LOG.md), [known issues](../ISSUES.md) and [roadmap](../ROADMAP.md).

Do not copy private environment files, tokens, SSH keys, database dumps, signing keys or diagnostic snapshots into documentation. Verification counts are dated observations, not promises of current inventory or uninterrupted uptime.
