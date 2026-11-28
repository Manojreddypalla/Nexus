# ROADMAP.md — Future Development & AI Agent Architecture

## Phase 4 — Future Capabilities (Deferred)
- **Windows Desktop Companion (`desktop-agent/`)**: `psutil` executable monitoring, idle detection, system tray, offline queue.
- **Server Hardware Monitoring Agent**: Optional lightweight agent for CPU, RAM, disk, and Docker health.
- **Integrated Readers & Players**: Native manga reader (single/double page, RTL, vertical scroll) and video playback.

## Future Local AI Agent Architecture
Nexus is structured with clean separation between HTTP routes (`backend/app/api/`) and domain services (`backend/app/services/`) so a future locally hosted LLM (via **Ollama**, **llama.cpp**, **LM Studio**, or an OpenAI-compatible endpoint) can interact with Nexus through **typed application tools** rather than unrestricted database or shell access:
- Read tools: `search_library`, `query_activity_history`, `summarize_statistics`, `recommend_from_library`.
- Write tools (with explicit user confirmation for destructive actions): `add_game`, `edit_metadata`, `create_collection`, `toggle_favorite`, `trigger_sync`.
