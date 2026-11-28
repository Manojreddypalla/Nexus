# DECISIONS.md — Architectural Decisions

1. **Single-User Architecture**: Removed multi-user registration and demo mode in v0.2 to keep Nexus focused, simple, and secure as a personal home-server OS.
2. **Dynamic Watch & Read Sidebars**: Replaced hardcoded Movies/TV/Anime/Manga/Comics sidebar routes with `provider_libraries` discovered from Jellyfin and Komga so adding or renaming libraries on the media server requires zero code changes in Nexus.
3. **Separate Provider Metadata & User Overrides**: `MetadataOverride` and `Artwork(source='local_upload')` ensure user edits are never overwritten by background syncs.
4. **Suppression Tables**: `SuppressedLibraryItem` and `SuppressedActivityEvent` prevent deleted imported items/events from being recreated on the next sync.
5. **Epic Games Import-Only**: Because Epic lacks a stable official consumer library API, Nexus provides a reliable Legendary JSON / CSV import workflow with duplicate detection rather than fragile cookie scraping.
