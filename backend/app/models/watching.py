from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.core import new_uuid, utcnow


class Movie(Base):
    __tablename__ = "movies"

    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), primary_key=True)
    runtime_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    director: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    cast_list: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    jellyfin_item_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    jellyfin_library_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    media_info_json: Mapped[Dict] = mapped_column(JSON, default=dict, nullable=False)

    library_item = relationship("LibraryItem", backref="movie_detail", uselist=False)


class TelevisionSeries(Base):
    __tablename__ = "television_series"

    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), primary_key=True)
    is_anime: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    total_seasons: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_episodes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    episode_runtime_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    series_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    jellyfin_item_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    jellyfin_library_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    library_item = relationship("LibraryItem", backref="tv_detail", uselist=False)
    seasons = relationship("Season", back_populates="series", cascade="all, delete-orphan", order_by="Season.season_number")
    episodes = relationship("Episode", back_populates="series", cascade="all, delete-orphan")


class Season(Base):
    __tablename__ = "seasons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    series_id: Mapped[str] = mapped_column(ForeignKey("television_series.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    season_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    overview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    jellyfin_item_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    series = relationship("TelevisionSeries", back_populates="seasons")
    episodes = relationship("Episode", back_populates="season", cascade="all, delete-orphan", order_by="Episode.episode_number")


class Episode(Base):
    __tablename__ = "episodes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    season_id: Mapped[str] = mapped_column(ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True)
    series_id: Mapped[str] = mapped_column(ForeignKey("television_series.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    episode_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    overview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    runtime_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    air_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    jellyfin_item_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    is_played: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    position_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    last_played_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    media_info_json: Mapped[Dict] = mapped_column(JSON, default=dict, nullable=False)

    season = relationship("Season", back_populates="episodes")
    series = relationship("TelevisionSeries", back_populates="episodes")


class WatchProgress(Base):
    __tablename__ = "watch_progress"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    episode_id: Mapped[Optional[str]] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    provider_watched: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    provider_position_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    provider_play_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    provider_last_played_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    local_status_override: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    local_position_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    completion_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class WatchSession(Base):
    __tablename__ = "watch_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    episode_id: Mapped[Optional[str]] = mapped_column(ForeignKey("episodes.id", ondelete="SET NULL"), nullable=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_estimated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class JellyfinQueueItem(Base):
    """Persisted Resume (Continue Watching) and Next Up entries from Jellyfin."""

    __tablename__ = "jellyfin_queue_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_connection_id: Mapped[str] = mapped_column(ForeignKey("provider_connections.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    jellyfin_user_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    queue_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # resume | next_up
    jellyfin_item_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    library_item_id: Mapped[Optional[str]] = mapped_column(ForeignKey("library_items.id", ondelete="SET NULL"), nullable=True)
    series_jellyfin_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    series_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    media_type: Mapped[str] = mapped_column(String(32), default="Episode", nullable=False)
    season_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    episode_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    overview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    position_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    runtime_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    completion_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    last_played_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    external_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    position_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
