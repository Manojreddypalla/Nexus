from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.core import new_uuid, utcnow


class GameProviderOwnership(Base):
    """Provider-specific ownership and nullable imported aggregates for a canonical game."""
    __tablename__ = "game_provider_ownerships"
    __table_args__ = (UniqueConstraint("provider_connection_id", "external_id", name="uq_game_provider_ownership"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.library_item_id", ondelete="CASCADE"), index=True)
    provider_connection_id: Mapped[Optional[str]] = mapped_column(ForeignKey("provider_connections.id", ondelete="SET NULL"), nullable=True, index=True)
    provider_type: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(255))
    account_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    playtime_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_played_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    acquired_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_owned: Mapped[bool] = mapped_column(Boolean, default=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProviderAuthAttempt(Base):
    __tablename__ = "provider_auth_attempts"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[Optional[str]] = mapped_column(ForeignKey("provider_connections.id", ondelete="CASCADE"), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)


class ProviderSyncLease(Base):
    __tablename__ = "provider_sync_leases"
    connection_id: Mapped[str] = mapped_column(ForeignKey("provider_connections.id", ondelete="CASCADE"), primary_key=True)
    token: Mapped[str] = mapped_column(String(36))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
