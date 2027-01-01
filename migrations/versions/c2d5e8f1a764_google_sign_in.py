"""Members who sign in with Google.

Revision ID: c2d5e8f1a764
Revises: a9c4e17f0b35
"""
from alembic import op
import sqlalchemy as sa


revision = 'c2d5e8f1a764'
down_revision = 'a9c4e17f0b35'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('google_id', sa.String(255), nullable=True))
    op.create_index('ix_users_google_id', 'users', ['google_id'], unique=True)


def downgrade():
    op.drop_index('ix_users_google_id', 'users')
    op.drop_column('users', 'google_id')
