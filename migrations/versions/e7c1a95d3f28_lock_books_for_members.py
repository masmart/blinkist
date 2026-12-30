"""Open books only to members with a subscription; the panel can undo it.

Revision ID: e7c1a95d3f28
Revises: b8d2f4a6c913
"""
from alembic import op

revision = 'e7c1a95d3f28'
down_revision = 'b8d2f4a6c913'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("DELETE FROM site_settings WHERE name = 'subscription_required'")
    op.execute(
        "INSERT INTO site_settings (name, value, created_at, updated_at) "
        "VALUES ('subscription_required', 'true', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
    )


def downgrade():
    op.execute("DELETE FROM site_settings WHERE name = 'subscription_required'")
