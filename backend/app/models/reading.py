from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.core import new_uuid, utcnow


class ReadingSeries(Base):
    __tablename__ = "reading_series"

    library_item_id: Mapped[str] = mapped_column(ForeignKey("library_items.id", ondelete="CASCADE"), primary_key=True)
    media_subtype: Mapped[str] = mapped_column(String(32), default="manga", nullable=False)  # manga | comic
    publication_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # Ongoing | Completed | Hiatus
    reading_status: Mapped[str] = mapped_column(String(32), default="plan_to_read", nullable=False)  # plan_to_read | reading | completed | on_hold | dropped | rereading
    total_books: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_pages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    komga_series_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    komga_library_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    komga_library_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    library_item = relationship("LibraryItem", backref="reading_detail", uselist=False)
    books = relationship("Book", back_populates="series", cascade="all, delete-orphan", order_by="Book.sort_number")
    progress_records = relationship("ReadingProgress", back_populates="series", cascade="all, delete-orphan")
    sessions = relationship("ReadingSession", back_populates="series", cascade="all, delete-orphan", order_by="ReadingSession.started_at.desc()")
    snapshots = relationship("ReadingProgressSnapshot", back_populates="series", cascade="all, delete-orphan")


class Book(Base):
    __tablename__ = "books"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    series_id: Mapped[str] = mapped_column(ForeignKey("reading_series.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    komga_book_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    number: Mapped[str] = mapped_column(String(32), default="1", nullable=False)
    sort_number: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    volume_label: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    chapters_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cover_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    release_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    series = relationship("ReadingSeries", back_populates="books")


class ReadingProgress(Base):
    __tablename__ = "reading_progress"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    series_id: Mapped[str] = mapped_column(ForeignKey("reading_series.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    book_id: Mapped[Optional[str]] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    provider_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    provider_page: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    provider_last_read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    local_completed_override: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    local_page_override: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    local_volumes_read: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    local_chapters_read: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    series = relationship("ReadingSeries", back_populates="progress_records")
    book = relationship("Book")


class ReadingSession(Base):
    __tablename__ = "reading_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    series_id: Mapped[str] = mapped_column(ForeignKey("reading_series.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    book_id: Mapped[Optional[str]] = mapped_column(ForeignKey("books.id", ondelete="SET NULL"), nullable=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pages_read: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chapters_read: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    series = relationship("ReadingSeries", back_populates="sessions")


class ReadingProgressSnapshot(Base):
    __tablename__ = "reading_progress_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    series_id: Mapped[str] = mapped_column(ForeignKey("reading_series.library_item_id", ondelete="CASCADE"), nullable=False, index=True)
    books_completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pages_read: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    series = relationship("ReadingSeries", back_populates="snapshots")
