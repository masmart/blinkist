"""Add reading progress, highlights, ratings, interests and an admin flag.

Revision ID: c93f5a7e2b41
Revises: b72e4d1a8c30
"""
from alembic import op
import sqlalchemy as sa


revision = 'c93f5a7e2b41'
down_revision = 'b72e4d1a8c30'
branch_labels = None
depends_on = None

IP_COLUMNS = (('creator_ip', False), ('updater_ip', False), ('deletor_ip', True))


def _resize_ips(old, new):
    for table in ('users', 'bookmarks', 'objects'):
        for column, nullable in IP_COLUMNS:
            op.alter_column(table, column, existing_type=sa.String(old), type_=sa.String(new), existing_nullable=nullable)


def _stamps():
    return (
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )


def upgrade():
    # An IPv6 address needs up to 45 characters.
    _resize_ips(15, 45)
    op.add_column('users', sa.Column('is_admin', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('users', 'password', existing_type=sa.String(140), type_=sa.String(255), existing_nullable=False)
    op.alter_column('books', 'rating', existing_type=sa.Integer(), type_=sa.Float(), existing_nullable=True)
    op.alter_column('collections', 'cover_image', existing_type=sa.String(255), type_=sa.String(2083), existing_nullable=False)
    op.create_index('ix_topics_deleted_at', 'topics', ['deleted_at'])

    op.create_table(
        'user_categories',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), primary_key=True),
        sa.Column('category_id', sa.Integer(), sa.ForeignKey('categories.id'), primary_key=True),
    )
    op.create_table(
        'reading_progress',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('book_id', sa.Integer(), sa.ForeignKey('books.id'), nullable=False),
        sa.Column('last_order', sa.Integer(), nullable=False),
        sa.Column('percent', sa.Integer(), nullable=False),
        sa.Column('finished_at', sa.DateTime()),
        *_stamps(),
        sa.UniqueConstraint('user_id', 'book_id', name='uq_progress_user_book'),
    )
    op.create_index('ix_reading_progress_book_id', 'reading_progress', ['book_id'])
    op.create_table(
        'highlights',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('idea_id', sa.Integer(), sa.ForeignKey('ideas.id'), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        *_stamps(),
    )
    op.create_index('ix_highlights_user_id', 'highlights', ['user_id'])
    op.create_index('ix_highlights_idea_id', 'highlights', ['idea_id'])
    op.create_table(
        'ratings',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('book_id', sa.Integer(), sa.ForeignKey('books.id'), nullable=False),
        sa.Column('score', sa.Integer(), nullable=False),
        *_stamps(),
        sa.UniqueConstraint('user_id', 'book_id', name='uq_rating_user_book'),
        sa.CheckConstraint('score BETWEEN 1 AND 5', name='ck_rating_score'),
    )
    op.create_index('ix_ratings_book_id', 'ratings', ['book_id'])

    # Imported books claim to have audio although no file was ever added.
    op.execute("""
        UPDATE books SET has_audio = EXISTS (
            SELECT 1 FROM audios WHERE audios.book_id = books.id AND audios.deleted_at IS NULL
        )
    """)


def downgrade():
    op.drop_table('ratings')
    op.drop_table('highlights')
    op.drop_table('reading_progress')
    op.drop_table('user_categories')
    op.drop_index('ix_topics_deleted_at', table_name='topics')
    op.alter_column('books', 'rating', existing_type=sa.Float(), type_=sa.Integer(), existing_nullable=True)
    op.drop_column('users', 'is_admin')
    # Widened text columns stay wide: shrinking them could cut stored values.
