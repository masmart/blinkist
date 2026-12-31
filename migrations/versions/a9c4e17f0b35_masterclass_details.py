"""Language, host and books of a class.

Revision ID: a9c4e17f0b35
Revises: f3b6d8e2c471
"""
from alembic import op
import sqlalchemy as sa


revision = 'a9c4e17f0b35'
down_revision = 'f3b6d8e2c471'
branch_labels = None
depends_on = None

TABLES = ('masterclass_before', 'masterclass_after')


def upgrade():
    op.add_column('masterclasses', sa.Column('language', sa.String(5), nullable=False, server_default='fa'))
    op.add_column('masterclasses', sa.Column('speaker_bio', sa.Text(), nullable=False, server_default=''))
    op.add_column('masterclasses', sa.Column('speaker_url', sa.String(2083), nullable=False, server_default=''))
    for table in TABLES:
        op.create_table(
            table,
            sa.Column('masterclass_id', sa.Integer(), sa.ForeignKey('masterclasses.id'), primary_key=True),
            sa.Column('book_id', sa.Integer(), sa.ForeignKey('books.id'), primary_key=True),
            sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
        )


def downgrade():
    for table in TABLES:
        op.drop_table(table)
    for column in ('speaker_url', 'speaker_bio', 'language'):
        op.drop_column('masterclasses', column)
