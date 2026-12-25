"""Remember the second at which a reader stopped listening.

Revision ID: e5a90b7d4c16
Revises: d18e6c3b9f52
"""
from alembic import op
import sqlalchemy as sa


revision = 'e5a90b7d4c16'
down_revision = 'd18e6c3b9f52'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('reading_progress', sa.Column('audio_second', sa.Integer(), nullable=False, server_default='0'))


def downgrade():
    op.drop_column('reading_progress', 'audio_second')
