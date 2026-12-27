"""Drafts, the free book by date, site settings, blocked accounts and kept order.

Revision ID: c4e9a7b21d58
Revises: a3d8f1c6b740
"""
from alembic import op
import sqlalchemy as sa


revision = 'c4e9a7b21d58'
down_revision = 'a3d8f1c6b740'
branch_labels = None
depends_on = None

ORDERED = (('book_authors', 'book_id', 'author_id'), ('book_categories', 'book_id', 'category_id'),
           ('collection_books', 'collection_id', 'book_id'))


def upgrade():
    op.add_column('books', sa.Column('is_draft', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('users', sa.Column('blocked_at', sa.DateTime(), nullable=True))
    # A recording without an idea is one of the whole book.
    with op.batch_alter_table('audios') as batch:
        batch.alter_column('idea_id', existing_type=sa.Integer(), nullable=True)
    postgres = op.get_bind().dialect.name == 'postgresql'
    for table, owner, other in ORDERED:
        op.add_column(table, sa.Column('position', sa.Integer(), nullable=False, server_default='0'))
        if postgres:
            # Until now the first row stored was the main one, so keep that order.
            op.execute(
                f'UPDATE {table} SET position = ranked.place FROM (SELECT {owner}, {other}, '
                f'row_number() OVER (PARTITION BY {owner} ORDER BY ctid) - 1 AS place FROM {table}) AS ranked '
                f'WHERE {table}.{owner} = ranked.{owner} AND {table}.{other} = ranked.{other}'
            )
    stamps = lambda: (
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_table(
        'daily_picks',
        sa.Column('day', sa.Date(), primary_key=True),
        sa.Column('book_id', sa.Integer(), sa.ForeignKey('books.id'), nullable=False),
        sa.Column('by_hand', sa.Boolean(), nullable=False),
        *stamps(),
    )
    op.create_table(
        'site_settings',
        sa.Column('name', sa.String(50), primary_key=True),
        sa.Column('value', sa.String(255), nullable=False),
        *stamps(),
    )


def downgrade():
    op.drop_table('site_settings')
    op.drop_table('daily_picks')
    for table, _, _ in ORDERED:
        op.drop_column(table, 'position')
    op.execute('DELETE FROM audios WHERE idea_id IS NULL')
    with op.batch_alter_table('audios') as batch:
        batch.alter_column('idea_id', existing_type=sa.Integer(), nullable=False)
    op.drop_column('users', 'blocked_at')
    op.drop_column('books', 'is_draft')
