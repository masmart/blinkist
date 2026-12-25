"""Add attempt limits, email verification, coupons, trials, site pages.

Revision ID: f7c21d9e8a35
Revises: e5a90b7d4c16
"""
from alembic import op
import sqlalchemy as sa


revision = 'f7c21d9e8a35'
down_revision = 'e5a90b7d4c16'
branch_labels = None
depends_on = None


def _stamps():
    return (
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )


def upgrade():
    op.create_table(
        'rate_hits',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('bucket', sa.String(64), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_rate_hits_bucket_time', 'rate_hits', ['bucket', 'created_at'])
    op.create_index('ix_rate_hits_created_at', 'rate_hits', ['created_at'])
    op.create_table(
        'site_pages',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('slug', sa.String(50), nullable=False, unique=True),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('published', sa.Boolean(), nullable=False),
        *_stamps(),
    )
    op.create_table(
        'contact_messages',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('answered_at', sa.DateTime()),
        *_stamps(),
    )
    op.create_table(
        'coupons',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('code', sa.String(40), nullable=False, unique=True),
        sa.Column('percent', sa.Integer(), nullable=False),
        sa.Column('max_uses', sa.Integer()),
        sa.Column('expires_at', sa.DateTime()),
        *_stamps(),
        sa.Column('deleted_at', sa.DateTime()),
        sa.CheckConstraint('percent BETWEEN 1 AND 100', name='ck_coupon_percent'),
    )
    op.create_index('ix_coupons_deleted_at', 'coupons', ['deleted_at'])
    op.add_column('orders', sa.Column('coupon_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_orders_coupon', 'orders', 'coupons', ['coupon_id'], ['id'])
    op.create_index('ix_orders_coupon_id', 'orders', ['coupon_id'])
    op.add_column('orders', sa.Column('discount', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('subscriptions', sa.Column('is_trial', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('subscriptions', sa.Column('reminded_at', sa.DateTime(), nullable=True))
    op.add_column('users', sa.Column('email_verified_at', sa.DateTime(), nullable=True))
    # Accounts made before this rule keep the access they already had.
    op.execute('UPDATE users SET email_verified_at = created_at')


def downgrade():
    op.drop_column('users', 'email_verified_at')
    op.drop_column('subscriptions', 'reminded_at')
    op.drop_column('subscriptions', 'is_trial')
    op.drop_column('orders', 'discount')
    op.drop_index('ix_orders_coupon_id', table_name='orders')
    op.drop_constraint('fk_orders_coupon', 'orders', type_='foreignkey')
    op.drop_column('orders', 'coupon_id')
    for table in ('coupons', 'contact_messages', 'site_pages', 'rate_hits'):
        op.drop_table(table)
