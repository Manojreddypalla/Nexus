"""Persistent library preferences and user-controlled game ordering."""
from alembic import op
import sqlalchemy as sa

revision = "006_library_preferences"
down_revision = "005_homelab"
branch_labels = None
depends_on = None


def upgrade():
    # Initial migrations use current model metadata for new installations.
    inspector = sa.inspect(op.get_bind())
    if "library_settings" not in {column["name"] for column in inspector.get_columns("user_preferences")}:
        op.add_column("user_preferences", sa.Column("library_settings", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    if "custom_sort_position" not in {column["name"] for column in inspector.get_columns("library_items")}:
        op.add_column("library_items", sa.Column("custom_sort_position", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("library_items", "custom_sort_position")
    op.drop_column("user_preferences", "library_settings")
