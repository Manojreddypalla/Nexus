"""jellyfin overhaul schema

Revision ID: 003_jellyfin_overhaul
Revises: 002_v02_production
Create Date: 2026-11-28

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "003_jellyfin_overhaul"
down_revision: Union[str, None] = "002_v02_production"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(inspector, table_name: str, column_name: str) -> bool:
    return any(c["name"] == column_name for c in inspector.get_columns(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "jellyfin_queue_items" not in tables:
        op.create_table(
            "jellyfin_queue_items",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("provider_connection_id", sa.String(36), sa.ForeignKey("provider_connections.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("jellyfin_user_id", sa.String(128), nullable=True),
            sa.Column("queue_type", sa.String(24), nullable=False),
            sa.Column("jellyfin_item_id", sa.String(128), nullable=False),
            sa.Column("library_item_id", sa.String(36), sa.ForeignKey("library_items.id", ondelete="SET NULL"), nullable=True),
            sa.Column("series_jellyfin_id", sa.String(128), nullable=True),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("series_title", sa.String(255), nullable=True),
            sa.Column("media_type", sa.String(32), nullable=False, server_default="Episode"),
            sa.Column("season_number", sa.Integer(), nullable=True),
            sa.Column("episode_number", sa.Integer(), nullable=True),
            sa.Column("overview", sa.Text(), nullable=True),
            sa.Column("position_seconds", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("runtime_seconds", sa.Integer(), nullable=True),
            sa.Column("completion_percent", sa.Float(), nullable=False, server_default="0"),
            sa.Column("last_played_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("image_url", sa.String(512), nullable=True),
            sa.Column("external_url", sa.String(512), nullable=True),
            sa.Column("position_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_jf_queue_conn_type", "jellyfin_queue_items", ["provider_connection_id", "queue_type"])

    li_cols = [
        ("provider_is_favorite", sa.Boolean(), sa.false()),
        ("in_watchlist", sa.Boolean(), sa.false()),
        ("community_rating", sa.Float(), None),
        ("critic_rating", sa.Float(), None),
        ("official_rating", sa.String(32), None),
        ("tagline", sa.String(512), None),
        ("studios", sa.JSON(), None),
        ("external_provider_ids", sa.JSON(), None),
        ("date_created_provider", sa.DateTime(timezone=True), None),
    ]
    for cname, ctype, default_val in li_cols:
        if not _column_exists(inspector, "library_items", cname):
            op.add_column("library_items", sa.Column(cname, ctype, nullable=(default_val is None), server_default=default_val))
    op.execute(sa.text("UPDATE library_items SET studios = '[]' WHERE studios IS NULL"))
    op.execute(sa.text("UPDATE library_items SET external_provider_ids = '{}' WHERE external_provider_ids IS NULL"))

    if not _column_exists(inspector, "movies", "media_info_json"):
        op.add_column("movies", sa.Column("media_info_json", sa.JSON(), nullable=True))
    op.execute(sa.text("UPDATE movies SET media_info_json = '{}' WHERE media_info_json IS NULL"))

    ep_cols = [
        ("is_played", sa.Boolean(), sa.false()),
        ("position_seconds", sa.Integer(), "0"),
        ("completion_percent", sa.Float(), "0"),
        ("last_played_at", sa.DateTime(timezone=True), None),
        ("media_info_json", sa.JSON(), None),
    ]
    for cname, ctype, default_val in ep_cols:
        if not _column_exists(inspector, "episodes", cname):
            op.add_column("episodes", sa.Column(cname, ctype, nullable=(default_val is None), server_default=default_val))
    op.execute(sa.text("UPDATE episodes SET media_info_json = '{}' WHERE media_info_json IS NULL"))


def downgrade() -> None:
    op.drop_table("jellyfin_queue_items")
