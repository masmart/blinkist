"""Create the schema that existed before the first recorded migration.

The original history started by altering tables that nothing created, so an
empty database could not be migrated. Databases that already carry a later
revision are not affected by this file.

Revision ID: 0a1b2c3d4e5f
Revises:
"""
from alembic import op
import sqlalchemy as sa


revision = '0a1b2c3d4e5f'
down_revision = None
branch_labels = None
depends_on = None


def _timestamps():
    return (
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(), nullable=True),
    )


def _audit():
    return (
        sa.Column('creator_ip', sa.String(15), nullable=False),
        sa.Column('updater_ip', sa.String(15), nullable=False),
        sa.Column('deletor_ip', sa.String(15), nullable=True),
    )


def _link(name, left, left_table, right, right_table):
    op.create_table(
        name,
        sa.Column(left, sa.Integer(), sa.ForeignKey(f'{left_table}.id'), primary_key=True),
        sa.Column(right, sa.Integer(), sa.ForeignKey(f'{right_table}.id'), primary_key=True),
    )


def upgrade():
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('full_name', sa.String(255)),
        sa.Column('first_name', sa.String(255)),
        sa.Column('last_name', sa.String(255)),
        sa.Column('email', sa.String(255), nullable=False, unique=True),
        sa.Column('password', sa.String(140), nullable=False),
        sa.Column('session_token', sa.String(100), unique=True),
        *_timestamps(), *_audit(),
    )
    op.create_table(
        'authors',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('original_name', sa.String(255), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('bio', sa.Text(), nullable=False),
        *_timestamps(),
    )
    op.create_table(
        'categories',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('slug', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('icon', sa.Text()),
        sa.Column('titles', sa.Integer()),
        sa.Column('original_name', sa.String(255), nullable=False),
        *_timestamps(),
    )
    op.create_table(
        'books',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('tagline', sa.String(255), nullable=False),
        sa.Column('tagline_html', sa.String(255), nullable=False),
        sa.Column('read_time', sa.Integer(), nullable=False),
        sa.Column('ideas', sa.Integer(), nullable=False),
        sa.Column('type', sa.String(120), nullable=False),
        sa.Column('has_audio', sa.Boolean(), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('published_at', sa.DateTime(), nullable=False),
        sa.Column('rating', sa.Integer()),
        sa.Column('total_rating', sa.Integer()),
        sa.Column('cover_image', sa.String(255)),
        sa.Column('purchase_url', sa.String(255)),
        sa.Column('slug', sa.String(255), nullable=False),
        sa.Column('original_title', sa.String(255), nullable=False),
        *_timestamps(),
    )
    op.create_table(
        'ideas',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('book_id', sa.Integer(), sa.ForeignKey('books.id'), nullable=False),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('order', sa.Integer(), nullable=False),
        *_timestamps(),
    )
    op.create_table(
        'audios',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('book_id', sa.Integer(), sa.ForeignKey('books.id'), nullable=False),
        sa.Column('file', sa.String(255), nullable=False),
        sa.Column('sample_file', sa.String(255)),
        sa.Column('order', sa.Integer(), nullable=False),
        *_timestamps(),
    )
    op.create_table(
        'topics',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('category_id', sa.Integer(), sa.ForeignKey('categories.id'), nullable=False),
        *_timestamps(),
    )
    op.create_table(
        'curators',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id')),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('avatar', sa.Text(), nullable=False),
        *_timestamps(),
    )
    op.create_table(
        'collections',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('curator_id', sa.Integer(), sa.ForeignKey('curators.id'), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('tagline', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('cover_image', sa.String(255), nullable=False),
        sa.Column('original_name', sa.String(255), nullable=False),
        *_timestamps(),
    )
    op.create_table(
        'bookmarks',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('book_id', sa.Integer(), sa.ForeignKey('books.id'), nullable=False),
        *_timestamps(), *_audit(),
    )
    _link('book_authors', 'book_id', 'books', 'author_id', 'authors')
    _link('book_categories', 'book_id', 'books', 'category_id', 'categories')
    _link('book_topics', 'book_id', 'books', 'topic_id', 'topics')
    _link('user_topics', 'user_id', 'users', 'topic_id', 'topics')
    _link('collection_books', 'collection_id', 'collections', 'book_id', 'books')


def downgrade():
    for table in (
        'collection_books', 'user_topics', 'book_topics', 'book_categories', 'book_authors',
        'bookmarks', 'collections', 'curators', 'topics', 'audios', 'ideas', 'books',
        'categories', 'authors', 'users',
    ):
        op.drop_table(table)
