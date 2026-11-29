import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False, default="Nexus User")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    preferences: Mapped[Optional["UserPreference"]] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    app_name: Mapped[str] = mapped_column(String(64), default="Nexus", nullable=False)
    app_logo_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    theme: Mapped[str] = mapped_column(String(32), default="dark", nullable=False)
    accent_color: Mapped[str] = mapped_column(String(32), default="#6366f1", nullable=False)
    background_image_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    sidebar_collapsed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_library_view: Mapped[str] = mapped_column(String(24), default="grid", nullable=False)
    card_size: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)
    library_settings: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    dashboard_widgets: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    date_format: Mapped[str] = mapped_column(String(32), default="MMM d, yyyy", nullable=False)
    time_format: Mapped[str] = mapped_column(String(16), default="24h", nullable=False)
    duration_format: Mapped[str] = mapped_column(String(16), default="hours_minutes", nullable=False)
    default_homepage: Mapped[str] = mapped_column(String(64), default="/", nullable=False)
    global_sync_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    max_artwork_cache_mb: Mapped[int] = mapped_column(Integer, default=1024, nullable=False)
    demo_mode_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="preferences")


class ProviderConnection(Base):
    __tablename__ = "provider_connections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # steam | jellyfin | komga | epic
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    base_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    encrypted_credentials: Mapped[str] = mapped_column(Text, default="", nullable=False)
    config_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_disconnected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_interval_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    activity_interval_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempted_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    libraries: Mapped[List["ProviderLibrary"]] = relationship(back_populates="provider_connection", cascade="all, delete-orphan")


class ProviderLibrary(Base):
    __tablename__ = "provider_libraries"
    __table_args__ = (UniqueConstraint("provider_connection_id", "external_library_id", name="uq_provider_lib_ext"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_connection_id: Mapped[str] = mapped_column(ForeignKey("provider_connections.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)  # jellyfin | komga
    external_library_id: Mapped[str] = mapped_column(String(255), nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    icon: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    media_category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_sync_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    provider_connection: Mapped["ProviderConnection"] = relationship(back_populates="libraries")


class LibraryItem(Base):
    __tablename__ = "library_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    media_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # game | movie | tv_show | anime | manga | comic
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    original_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sort_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    custom_sort_position: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    release_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    genres: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    developer: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    publisher: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    author: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    artist: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)  # manual | steam | jellyfin | komga | standalone
    status: Mapped[str] = mapped_column(String(32), default="not_started", nullable=False, index=True)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    provider_is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    in_watchlist: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    provider_library_id: Mapped[Optional[str]] = mapped_column(ForeignKey("provider_libraries.id", ondelete="SET NULL"), nullable=True, index=True)
    is_available_on_provider: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    community_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    critic_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    official_rating: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    tagline: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    studios: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    external_provider_ids: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    date_created_provider: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    custom_fields: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    external_identifiers: Mapped[List["ExternalIdentifier"]] = relationship(back_populates="library_item", cascade="all, delete-orphan")
    imported_metadata: Mapped[List["ImportedMetadata"]] = relationship(back_populates="library_item", cascade="all, delete-orphan")
    overrides: Mapped[List["MetadataOverride"]] = relationship(back_populates="library_item", cascade="all, delete-orphan")
    artworks: Mapped[List["Artwork"]] = relationship(back_populates="library_item", cascade="all, delete-orphan")
    tags: Mapped[List["LibraryItemTag"]] = relationship(back_populates="library_item", cascade="all, delete-orphan")
    ratings: Mapped[List["Rating"]] = relationship(back_populates="library_item", cascade="all, delete-orphan")
    reviews: Mapped[List["Review"]] = relationship(back_populates="library_item", cascade="all, delete-orphan")


class ExternalIdentifier(Base):
    __tablename__ = "external_identifiers"
    __table_args__ = (
        UniqueConstraint("provider_connection_id", "external_id", name="uq_provider_external_id"),
        Index("ix_ext_provider_id", "provider_type", "external_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_connection_id: Mapped[Optional[str]] = mapped_column(ForeignKey("provider_connections.id", ondelete="SET NULL"), nullable=True)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    external_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    library_item: Mapped["LibraryItem"] = relationship(back_populates="external_identifiers")


class ImportedMetadata(Base):
    __tablename__ = "imported_metadata"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)
    data_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    library_item: Mapped["LibraryItem"] = relationship(back_populates="imported_metadata")


class MetadataOverride(Base):
    __tablename__ = "metadata_overrides"
    __table_args__ = (UniqueConstraint("library_item_id", "field_name", name="uq_item_override_field"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    value_json: Mapped[Any] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    library_item: Mapped["LibraryItem"] = relationship(back_populates="overrides")


class Artwork(Base):
    __tablename__ = "artwork"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    library_item_id: Mapped[Optional[str]] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), nullable=True, index=True)
    collection_id: Mapped[Optional[str]] = mapped_column(ForeignKey("collections.id", ondelete="CASCADE"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # cover | banner | logo | icon | screenshot
    source: Mapped[str] = mapped_column(String(32), default="local_upload", nullable=False)  # local_upload | provider_url | demo
    file_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    library_item: Mapped[Optional["LibraryItem"]] = relationship(back_populates="artworks")


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_user_tag_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)


class LibraryItemTag(Base):
    __tablename__ = "library_item_tags"
    __table_args__ = (UniqueConstraint("library_item_id", "tag_id", name="uq_item_tag"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    tag_id: Mapped[str] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), nullable=False, index=True)

    library_item: Mapped["LibraryItem"] = relationship(back_populates="tags")
    tag: Mapped["Tag"] = relationship()


class Rating(Base):
    __tablename__ = "ratings"
    __table_args__ = (UniqueConstraint("user_id", "library_item_id", name="uq_user_item_rating"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    score: Mapped[float] = mapped_column(Float, nullable=False)  # 0.0 to 10.0
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    library_item: Mapped["LibraryItem"] = relationship(back_populates="ratings")


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_spoiler: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    library_item: Mapped["LibraryItem"] = relationship(back_populates="reviews")


class SuppressedLibraryItem(Base):
    __tablename__ = "suppressed_library_items"
    __table_args__ = (UniqueConstraint("provider_connection_id", "external_id", name="uq_suppressed_ext_item"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_connection_id: Mapped[str] = mapped_column(ForeignKey("provider_connections.id", ondelete="CASCADE"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Collection(Base):
    __tablename__ = "collections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    icon: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    cover_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    banner_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_dynamic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    filter_rules: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    items: Mapped[List["CollectionItem"]] = relationship(back_populates="collection", cascade="all, delete-orphan", order_by="CollectionItem.position")


class CollectionItem(Base):
    __tablename__ = "collection_items"
    __table_args__ = (UniqueConstraint("collection_id", "library_item_id", name="uq_collection_item"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    collection_id: Mapped[str] = mapped_column(ForeignKey("collections.id", ondelete="CASCADE"), nullable=False, index=True)
    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), nullable=False, index=True)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    collection: Mapped["Collection"] = relationship(back_populates="items")
    library_item: Mapped["LibraryItem"] = relationship()
