from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from app.core.database import Base
from app.models.core import new_uuid, utcnow


class Game(Base):
    __tablename__ = "games"

    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), primary_key=True)
    steam_appid: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)

    # Playtime accounting (all in integer seconds)
    steam_playtime_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    steam_recent_2w_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    manual_sessions_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    adjustment_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    display_override_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    effective_playtime_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    overlap_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    overlap_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    first_played_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_played_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completion_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    purchase_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    purchase_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    trailer_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_installed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    installed_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    library_item = relationship("LibraryItem", backref=backref("game_detail", uselist=False), uselist=False)
    installations = relationship("GameInstallation", back_populates="game", cascade="all, delete-orphan")
    sessions = relationship("GamingSession", back_populates="game", cascade="all, delete-orphan", order_by="GamingSession.started_at.desc()")
    adjustments = relationship("PlaytimeAdjustment", back_populates="game", cascade="all, delete-orphan")
    snapshots = relationship("PlaytimeSnapshot", back_populates="game", cascade="all, delete-orphan")
    achievements = relationship("Achievement", back_populates="game", cascade="all, delete-orphan")


class GameInstallation(Base):
    __tablename__ = "game_installations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(120), default="Primary PC", nullable=False)
    install_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    executable_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    launch_args: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    platform: Mapped[str] = mapped_column(String(64), default="Windows", nullable=False)
    storage_location: Mapped[str] = mapped_column(String(64), default="Local Drive", nullable=False)
    size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    game = relationship("Game", back_populates="installations")


class GamingSession(Base):
    __tablename__ = "gaming_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)  # manual | timer | desktop_agent | imported
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    overlaps_steam: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    game = relationship("Game", back_populates="sessions")


class PlaytimeAdjustment(Base):
    __tablename__ = "playtime_adjustments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    delta_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), default="Historical playtime adjustment", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    game = relationship("Game", back_populates="adjustments")


class PlaytimeSnapshot(Base):
    __tablename__ = "playtime_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    provider_connection_id: Mapped[Optional[str]] = mapped_column(ForeignKey("provider_connections.id", ondelete="SET NULL"), nullable=True)
    steam_total_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    steam_recent_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    game = relationship("Game", back_populates="snapshots")


class Achievement(Base):
    __tablename__ = "achievements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    icon_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_unlocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    unlocked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    global_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    game = relationship("Game", back_populates="achievements")
