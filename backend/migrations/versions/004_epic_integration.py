"""Add provider game ownership and short-lived Epic auth attempts without altering user data."""
from alembic import op
from app.models.provider_gaming import GameProviderOwnership, ProviderAuthAttempt, ProviderSyncLease

revision = "004_epic_integration"
down_revision = "003_jellyfin_overhaul"
branch_labels = None
depends_on = None


def upgrade():
    GameProviderOwnership.__table__.create(op.get_bind(), checkfirst=True)
    ProviderAuthAttempt.__table__.create(op.get_bind(), checkfirst=True)
    ProviderSyncLease.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    ProviderSyncLease.__table__.drop(op.get_bind(), checkfirst=True)
    ProviderAuthAttempt.__table__.drop(op.get_bind(), checkfirst=True)
    GameProviderOwnership.__table__.drop(op.get_bind(), checkfirst=True)
