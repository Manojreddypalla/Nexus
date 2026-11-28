"""Nexus Desktop Companion Prototype Stub (Phase 4).

This module defines the client contract for the future Windows system-tray
companion that monitors local game processes via `psutil` and reports sessions
to the Nexus REST API.
"""
from dataclasses import dataclass
from datetime import datetime


@dataclass
class CompanionSessionPayload:
    library_item_id: str
    executable_name: str
    started_at: datetime
    ended_at: datetime
    duration_seconds: int
    idle_seconds: int = 0
    source: str = "desktop_agent"


def build_session_request(payload: CompanionSessionPayload) -> dict:
    return {
        "started_at": payload.started_at.isoformat(),
        "ended_at": payload.ended_at.isoformat(),
        "duration_seconds": payload.duration_seconds,
        "source": payload.source,
        "notes": f"Tracked executable: {payload.executable_name} (idle: {payload.idle_seconds}s)",
    }
