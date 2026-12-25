"""Add plans, orders and subscriptions.

Revision ID: d18e6c3b9f52
Revises: c93f5a7e2b41
"""
from alembic import op
import sqlalchemy as sa


revision = 'd18e6c3b9f52'
down_revision = 'c93f5a7e2b41'
branch_labels = None
depends_on = None


def _stamps():
    return (
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )


def upgrade():
    op.create_table(
        'plans',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.String(255), nullable=False),
        sa.Column('days', sa.Integer(), nullable=False),
        sa.Column('price', sa.Integer(), nullable=False),
        sa.Column('on_sale', sa.Boolean(), nullable=False),
        *_stamps(),
        sa.Column('deleted_at', sa.DateTime()),
    )
    op.create_index('ix_plans_deleted_at', 'plans', ['deleted_at'])
    op.create_table(
        'orders',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('token', sa.String(64), nullable=False, unique=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('plan_id', sa.Integer(), sa.ForeignKey('plans.id'), nullable=False),
        sa.Column('plan_name', sa.String(255), nullable=False),
        sa.Column('days', sa.Integer(), nullable=False),
        sa.Column('amount', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('gateway', sa.String(50), nullable=False),
        sa.Column('authority', sa.String(255)),
        sa.Column('receipt', sa.String(255)),
        sa.Column('paid_at', sa.DateTime()),
        *_stamps(),
        sa.UniqueConstraint('gateway', 'authority', name='uq_order_gateway_authority'),
    )
    op.create_index('ix_orders_user_id', 'orders', ['user_id'])
    op.create_index('ix_orders_status', 'orders', ['status'])
    op.create_table(
        'subscriptions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id'), unique=True),
        sa.Column('granted_by', sa.Integer(), sa.ForeignKey('users.id')),
        sa.Column('starts_at', sa.DateTime(), nullable=False),
        sa.Column('ends_at', sa.DateTime(), nullable=False),
        sa.Column('revoked_at', sa.DateTime()),
        *_stamps(),
    )
    op.create_index('ix_subscriptions_user_id', 'subscriptions', ['user_id'])
    op.create_index('ix_subscriptions_ends_at', 'subscriptions', ['ends_at'])


def downgrade():
    op.drop_table('subscriptions')
    op.drop_table('orders')
    op.drop_table('plans')
