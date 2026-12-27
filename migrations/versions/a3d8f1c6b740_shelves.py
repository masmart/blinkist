"""Add members' own shelves of books.

Revision ID: a3d8f1c6b740
Revises: f7c21d9e8a35
"""
from alembic import op
import sqlalchemy as sa


revision = 'a3d8f1c6b740'
down_revision = 'f7c21d9e8a35'
branch_labels = None
depends_on = None


def _stamps():
    return (
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )


def upgrade():
    op.create_table(
        'shelves',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('name', sa.String(80), nullable=False),
        sa.Column('token', sa.String(64), unique=True),
        *_stamps(),
    )
    op.create_index('ix_shelves_user_id', 'shelves', ['user_id'])
    op.create_table(
        'shelf_books',
        sa.Column('shelf_id', sa.Integer(), sa.ForeignKey('shelves.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('book_id', sa.Integer(), sa.ForeignKey('books.id'), primary_key=True),
        *_stamps(),
    )
    op.create_index('ix_shelf_books_book_id', 'shelf_books', ['book_id'])


def downgrade():
    op.drop_table('shelf_books')
    op.drop_table('shelves')
