"""v0.2 production schema and demo data cleanup

Revision ID: 002_v02_production
Revises: 001_initial
Create Date: 2026-11-28

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002_v02_production"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(inspector, table_name: str, column_name: str) -> bool:
    return any(c["name"] == column_name for c in inspector.get_columns(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "provider_libraries" not in tables:
        op.create_table(
            "provider_libraries",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("provider_connection_id", sa.String(36), sa.ForeignKey("provider_connections.id", ondelete="CASCADE"), nullable=False),
            sa.Column("provider_type", sa.String(32), nullable=False),
            sa.Column("external_library_id", sa.String(255), nullable=False),
            sa.Column("original_name", sa.String(255), nullable=False),
            sa.Column("display_name", sa.String(255), nullable=True),
            sa.Column("icon", sa.String(64), nullable=True),
            sa.Column("media_category", sa.String(64), nullable=True),
            sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("is_sync_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("provider_connection_id", "external_library_id", name="uq_provider_lib_ext"),
        )
        op.create_index("ix_provider_libraries_conn", "provider_libraries", ["provider_connection_id"])

    if "suppressed_library_items" not in tables:
        op.create_table(
            "suppressed_library_items",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("provider_connection_id", sa.String(36), sa.ForeignKey("provider_connections.id", ondelete="CASCADE"), nullable=False),
            sa.Column("external_id", sa.String(255), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("provider_connection_id", "external_id", name="uq_suppressed_ext_item"),
        )

    if "suppressed_activity_events" not in tables:
        op.create_table(
            "suppressed_activity_events",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("dedup_key", sa.String(255), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_suppressed_act_user", "suppressed_activity_events", ["user_id"])

    # Add new columns idempotently
    pref_cols = [
        ("timezone", sa.String(64), "UTC"),
        ("date_format", sa.String(32), "MMM d, yyyy"),
        ("time_format", sa.String(16), "24h"),
        ("duration_format", sa.String(16), "hours_minutes"),
        ("default_homepage", sa.String(64), "/"),
        ("global_sync_enabled", sa.Boolean(), sa.true()),
        ("max_artwork_cache_mb", sa.Integer(), "1024"),
    ]
    for cname, ctype, default_val in pref_cols:
        if not _column_exists(inspector, "user_preferences", cname):
            op.add_column("user_preferences", sa.Column(cname, ctype, nullable=False, server_default=default_val))

    conn_cols = [
        ("is_paused", sa.Boolean(), sa.false()),
        ("activity_interval_seconds", sa.Integer(), "60"),
        ("last_attempted_sync_at", sa.DateTime(timezone=True), None),
        ("consecutive_failures", sa.Integer(), "0"),
        ("next_retry_at", sa.DateTime(timezone=True), None),
    ]
    for cname, ctype, default_val in conn_cols:
        if not _column_exists(inspector, "provider_connections", cname):
            op.add_column(
                "provider_connections",
                sa.Column(cname, ctype, nullable=(default_val is None), server_default=default_val),
            )

    if not _column_exists(inspector, "library_items", "provider_library_id"):
        op.add_column("library_items", sa.Column("provider_library_id", sa.String(36), nullable=True))
    if not _column_exists(inspector, "library_items", "is_available_on_provider"):
        op.add_column("library_items", sa.Column("is_available_on_provider", sa.Boolean(), nullable=False, server_default=sa.true()))

    if not _column_exists(inspector, "reviews", "is_spoiler"):
        op.add_column("reviews", sa.Column("is_spoiler", sa.Boolean(), nullable=False, server_default=sa.false()))

    act_cols = [
        ("notes", sa.Text(), None),
        ("started_at", sa.DateTime(timezone=True), None),
        ("ended_at", sa.DateTime(timezone=True), None),
        ("progress_before", sa.JSON(), None),
        ("progress_after", sa.JSON(), None),
    ]
    for cname, ctype, default_val in act_cols:
        if not _column_exists(inspector, "activity_events", cname):
            op.add_column("activity_events", sa.Column(cname, ctype, nullable=True))

    # Remove any legacy demo records without touching real user data
    op.execute(sa.text("DELETE FROM activity_events WHERE is_demo = true"))
    op.execute(sa.text("DELETE FROM collections WHERE is_demo = true"))
    op.execute(sa.text("DELETE FROM library_items WHERE is_demo = true"))
    op.execute(sa.text("DELETE FROM users WHERE username = 'demo'"))


def downgrade() -> None:
    op.drop_table("suppressed_activity_events")
    op.drop_table("suppressed_library_items")
    op.drop_table("provider_libraries")
