"""Persistent SSH host configurations, samples, availability and action audit."""
from alembic import op
from app.models.homelab import ManagedHost, HostSample, AvailabilityMonitor, AvailabilitySample, ManagementAudit, ManagementApproval

revision = "005_homelab"
down_revision = "004_epic_integration"
branch_labels = None
depends_on = None
TABLES = [ManagedHost, HostSample, AvailabilityMonitor, AvailabilitySample, ManagementAudit, ManagementApproval]

def upgrade():
    for model in TABLES:
        model.__table__.create(op.get_bind(), checkfirst=True)

def downgrade():
    for model in reversed(TABLES):
        model.__table__.drop(op.get_bind(), checkfirst=True)
