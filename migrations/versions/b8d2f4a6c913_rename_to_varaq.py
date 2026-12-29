"""Rename the product to Varaq in the curators and collections it signs.

Revision ID: b8d2f4a6c913
Revises: c4e9a7b21d58
"""
from alembic import op

revision = 'b8d2f4a6c913'
down_revision = 'c4e9a7b21d58'
branch_labels = None
depends_on = None

# The old name is also the start of the ordinary word for "handbook" (کتابچه), which stays.
COLUMNS = (('curators', 'name'), ('collections', 'name'), ('collections', 'tagline'), ('collections', 'description'))


def upgrade():
    for table, column in COLUMNS:
        op.execute(f"UPDATE {table} SET {column} = regexp_replace({column}, 'کتابچ(?!ه)', 'ورق', 'g') WHERE {column} ~ 'کتابچ(?!ه)'")


def downgrade():
    """The old name is not put back: other texts may use the new one on their own."""
