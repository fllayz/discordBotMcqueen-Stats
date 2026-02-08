
"""add rollback system

Revision ID: b2c3d4e5f6g7
Revises: a1b2c3d4e5f6
Create Date: 2026-02-08 14:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b2c3d4e5f6g7'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create rollback_threads table
    op.create_table('rollback_threads',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('guild_id', sa.BigInteger(), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('thread_id', sa.BigInteger(), nullable=False),
    sa.Column('parent_channel_id', sa.BigInteger(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=True),
    sa.Column('is_archived', sa.Boolean(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('last_activity_at', sa.DateTime(), nullable=True),
    sa.Column('archived_at', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('thread_id')
    )
    op.create_index(op.f('ix_rollback_threads_guild_id'), 'rollback_threads', ['guild_id'], unique=False)
    op.create_index(op.f('ix_rollback_threads_id'), 'rollback_threads', ['id'], unique=False)
    op.create_index(op.f('ix_rollback_threads_user_id'), 'rollback_threads', ['user_id'], unique=False)

    # Create rollback_reports table
    op.create_table('rollback_reports',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('thread_id', sa.Integer(), nullable=False),
    sa.Column('guild_id', sa.BigInteger(), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('report_type', sa.String(length=64), nullable=False),
    sa.Column('subject', sa.String(length=255), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('evidence_urls', sa.Text(), nullable=True),
    sa.Column('screenshots_count', sa.Integer(), nullable=True),
    sa.Column('videos_count', sa.Integer(), nullable=True),
    sa.Column('reported_user_id', sa.BigInteger(), nullable=True),
    sa.Column('reported_family', sa.String(length=255), nullable=True),
    sa.Column('incident_date', sa.DateTime(), nullable=True),
    sa.Column('incident_location', sa.String(length=255), nullable=True),
    sa.Column('status', sa.String(length=32), nullable=True),
    sa.Column('priority', sa.String(length=32), nullable=True),
    sa.Column('assigned_admin_id', sa.BigInteger(), nullable=True),
    sa.Column('resolution', sa.Text(), nullable=True),
    sa.Column('resolution_date', sa.DateTime(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('updated_at', sa.DateTime(), nullable=True),
    sa.Column('closed_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['thread_id'], ['rollback_threads.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_rollback_reports_guild_id'), 'rollback_reports', ['guild_id'], unique=False)
    op.create_index(op.f('ix_rollback_reports_id'), 'rollback_reports', ['id'], unique=False)
    op.create_index(op.f('ix_rollback_reports_user_id'), 'rollback_reports', ['user_id'], unique=False)

    # Create rollback_messages table
    op.create_table('rollback_messages',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('report_id', sa.Integer(), nullable=False),
    sa.Column('message_id', sa.BigInteger(), nullable=False),
    sa.Column('author_id', sa.BigInteger(), nullable=False),
    sa.Column('author_role', sa.String(length=32), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('attachments', sa.Text(), nullable=True),
    sa.Column('is_deleted', sa.Boolean(), nullable=True),
    sa.Column('is_edited', sa.Boolean(), nullable=True),
    sa.Column('original_content', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('edited_at', sa.DateTime(), nullable=True),
    sa.Column('deleted_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['report_id'], ['rollback_reports.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('message_id')
    )
    op.create_index(op.f('ix_rollback_messages_author_id'), 'rollback_messages', ['author_id'], unique=False)
    op.create_index(op.f('ix_rollback_messages_id'), 'rollback_messages', ['id'], unique=False)

    # Create rollback_audit_logs table
    op.create_table('rollback_audit_logs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('guild_id', sa.BigInteger(), nullable=False),
    sa.Column('actor_id', sa.BigInteger(), nullable=False),
    sa.Column('actor_role', sa.String(length=32), nullable=False),
    sa.Column('action_type', sa.String(length=64), nullable=False),
    sa.Column('target_type', sa.String(length=64), nullable=False),
    sa.Column('target_id', sa.BigInteger(), nullable=False),
    sa.Column('details', sa.Text(), nullable=True),
    sa.Column('ip_address', sa.String(length=45), nullable=True),
    sa.Column('user_agent', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_rollback_audit_logs_actor_id'), 'rollback_audit_logs', ['actor_id'], unique=False)
    op.create_index(op.f('ix_rollback_audit_logs_guild_id'), 'rollback_audit_logs', ['guild_id'], unique=False)
    op.create_index(op.f('ix_rollback_audit_logs_id'), 'rollback_audit_logs', ['id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_rollback_audit_logs_id'), table_name='rollback_audit_logs')
    op.drop_index(op.f('ix_rollback_audit_logs_guild_id'), table_name='rollback_audit_logs')
    op.drop_index(op.f('ix_rollback_audit_logs_actor_id'), table_name='rollback_audit_logs')
    op.drop_table('rollback_audit_logs')
    
    op.drop_index(op.f('ix_rollback_messages_id'), table_name='rollback_messages')
    op.drop_index(op.f('ix_rollback_messages_author_id'), table_name='rollback_messages')
    op.drop_table('rollback_messages')
    
    op.drop_index(op.f('ix_rollback_reports_user_id'), table_name='rollback_reports')
    op.drop_index(op.f('ix_rollback_reports_id'), table_name='rollback_reports')
    op.drop_index(op.f('ix_rollback_reports_guild_id'), table_name='rollback_reports')
    op.drop_table('rollback_reports')
    
    op.drop_index(op.f('ix_rollback_threads_user_id'), table_name='rollback_threads')
    op.drop_index(op.f('ix_rollback_threads_id'), table_name='rollback_threads')
    op.drop_index(op.f('ix_rollback_threads_guild_id'), table_name='rollback_threads')
    op.drop_table('rollback_threads')
