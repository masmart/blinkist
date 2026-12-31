"""Classes, infographics, book languages, letters, gifts and connection checks.

Revision ID: f3b6d8e2c471
Revises: e7c1a95d3f28
"""
from alembic import op
import sqlalchemy as sa


revision = 'f3b6d8e2c471'
down_revision = 'e7c1a95d3f28'
branch_labels = None
depends_on = None


def stamps():
    return (
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )


def upgrade():
    op.add_column('books', sa.Column('language', sa.String(5), nullable=False, server_default='fa'))
    op.create_index('ix_books_language', 'books', ['language'])
    op.add_column('users', sa.Column('languages', sa.String(100), nullable=True))
    op.add_column('users', sa.Column('letters', sa.String(100), nullable=False, server_default=''))
    op.add_column('orders', sa.Column('is_gift', sa.Boolean(), nullable=False, server_default=sa.false()))

    op.create_table(
        'masterclasses',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('subtitle', sa.String(255), nullable=False),
        sa.Column('speaker', sa.String(255), nullable=False),
        sa.Column('speaker_image', sa.String(2083), nullable=True),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('starts_at', sa.DateTime(), nullable=False, index=True),
        sa.Column('minutes', sa.Integer(), nullable=False),
        sa.Column('color', sa.String(20), nullable=False),
        sa.Column('join_url', sa.String(2083), nullable=False),
        sa.Column('recording_url', sa.String(2083), nullable=False),
        sa.Column('is_draft', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('deleted_at', sa.DateTime(), nullable=True, index=True),
        *stamps(),
    )
    op.create_table(
        'masterclass_seats',
        sa.Column('masterclass_id', sa.Integer(), sa.ForeignKey('masterclasses.id'), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), primary_key=True, index=True),
        *stamps(),
    )
    op.create_table(
        'infographics',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('image', sa.String(2083), nullable=False),
        sa.Column('book_id', sa.Integer(), sa.ForeignKey('books.id'), nullable=True, index=True),
        sa.Column('is_draft', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('deleted_at', sa.DateTime(), nullable=True, index=True),
        *stamps(),
    )
    op.create_table(
        'mailings',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('period', sa.String(40), nullable=True),
        sa.Column('subject', sa.String(255), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('rounds', sa.Integer(), nullable=False),
        sa.Column('finished_at', sa.DateTime(), nullable=True, index=True),
        *stamps(),
        sa.UniqueConstraint('kind', 'period', name='uq_mailing_kind_period'),
    )
    op.create_table(
        'mail_deliveries',
        sa.Column('mailing_id', sa.Integer(), sa.ForeignKey('mailings.id'), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), primary_key=True),
        *stamps(),
    )
    op.create_table(
        'gifts',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('code', sa.String(20), nullable=False, unique=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('days', sa.Integer(), nullable=False),
        sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id'), nullable=True, unique=True),
        sa.Column('buyer_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('redeemed_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True, index=True),
        sa.Column('redeemed_at', sa.DateTime(), nullable=True),
        sa.Column('cancelled_at', sa.DateTime(), nullable=True),
        *stamps(),
    )
    with op.batch_alter_table('subscriptions') as batch:
        batch.add_column(sa.Column('gift_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_subscriptions_gift', 'gifts', ['gift_id'], ['id'])
        batch.create_unique_constraint('uq_subscription_gift', ['gift_id'])
    op.create_table(
        'connection_checks',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('code', sa.String(12), nullable=False, unique=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('server_ms', sa.Integer(), nullable=True),
        sa.Column('can_read', sa.Boolean(), nullable=False),
        sa.Column('sound', sa.String(20), nullable=False),
        sa.Column('browser', sa.String(255), nullable=False),
        *stamps(),
    )


def downgrade():
    op.drop_table('connection_checks')
    with op.batch_alter_table('subscriptions') as batch:
        batch.drop_constraint('uq_subscription_gift', type_='unique')
        batch.drop_constraint('fk_subscriptions_gift', type_='foreignkey')
        batch.drop_column('gift_id')
    for table in ('gifts', 'mail_deliveries', 'mailings', 'infographics', 'masterclass_seats', 'masterclasses'):
        op.drop_table(table)
    op.drop_column('orders', 'is_gift')
    op.drop_column('users', 'letters')
    op.drop_column('users', 'languages')
    op.drop_index('ix_books_language', table_name='books')
    op.drop_column('books', 'language')
