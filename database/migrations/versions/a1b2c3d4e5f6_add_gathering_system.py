
"""add gathering system

Revision ID: a1b2c3d4e5f6
Revises: 62c880fa4570
Create Date: 2026-02-08 12:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '62c880fa4570'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create gatherings table
    op.create_table('gatherings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('guild_id', sa.BigInteger(), nullable=False),
    sa.Column('creator_id', sa.BigInteger(), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('category', sa.String(length=64), nullable=True),
    sa.Column('gathering_type', sa.String(length=32), nullable=True),
    sa.Column('max_participants', sa.Integer(), nullable=True),
    sa.Column('required_role_ids', sa.Text(), nullable=True),
    sa.Column('start_time', sa.DateTime(), nullable=True),
    sa.Column('auto_close_at', sa.DateTime(), nullable=True),
    sa.Column('recurring_pattern', sa.Text(), nullable=True),
    sa.Column('auto_assign_role_id', sa.BigInteger(), nullable=True),
    sa.Column('notification_enabled', sa.Boolean(), nullable=True),
    sa.Column('is_private', sa.Boolean(), nullable=True),
    sa.Column('status', sa.String(length=32), nullable=True),
    sa.Column('message_id', sa.BigInteger(), nullable=True),
    sa.Column('channel_id', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('updated_at', sa.DateTime(), nullable=True),
    sa.Column('closed_at', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_gatherings_guild_id'), 'gatherings', ['guild_id'], unique=False)
    op.create_index(op.f('ix_gatherings_id'), 'gatherings', ['id'], unique=False)

    # Create gathering_participants table
    op.create_table('gathering_participants',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('gathering_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=True),
    sa.Column('joined_at', sa.DateTime(), nullable=True),
    sa.Column('left_at', sa.DateTime(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['gathering_id'], ['gatherings.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_gathering_participants_id'), 'gathering_participants', ['id'], unique=False)
    op.create_index(op.f('ix_gathering_participants_user_id'), 'gathering_participants', ['user_id'], unique=False)

    # Create gathering_templates table
    op.create_table('gathering_templates',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('guild_id', sa.BigInteger(), nullable=False),
    sa.Column('creator_id', sa.BigInteger(), nullable=False),
    sa.Column('template_name', sa.String(length=255), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('category', sa.String(length=64), nullable=True),
    sa.Column('gathering_type', sa.String(length=32), nullable=True),
    sa.Column('max_participants', sa.Integer(), nullable=True),
    sa.Column('required_role_ids', sa.Text(), nullable=True),
    sa.Column('auto_assign_role_id', sa.BigInteger(), nullable=True),
    sa.Column('notification_enabled', sa.Boolean(), nullable=True),
    sa.Column('is_private', sa.Boolean(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('updated_at', sa.DateTime(), nullable=True),
    sa.Column('usage_count', sa.Integer(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_gathering_templates_guild_id'), 'gathering_templates', ['guild_id'], unique=False)
    op.create_index(op.f('ix_gathering_templates_id'), 'gathering_templates', ['id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_gathering_templates_id'), table_name='gathering_templates')
    op.drop_index(op.f('ix_gathering_templates_guild_id'), table_name='gathering_templates')
    op.drop_table('gathering_templates')
    
    op.drop_index(op.f('ix_gathering_participants_user_id'), table_name='gathering_participants')
    op.drop_index(op.f('ix_gathering_participants_id'), table_name='gathering_participants')
    op.drop_table('gathering_participants')
    
    op.drop_index(op.f('ix_gatherings_id'), table_name='gatherings')
    op.drop_index(op.f('ix_gatherings_guild_id'), table_name='gatherings')
    op.drop_table('gatherings')
