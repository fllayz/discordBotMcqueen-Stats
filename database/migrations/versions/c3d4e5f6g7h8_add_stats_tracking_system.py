"""add stats tracking system

Revision ID: c3d4e5f6g7h8
Revises: b2c3d4e5f6g7
Create Date: 2024-02-08 18:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c3d4e5f6g7h8'
down_revision = 'b2c3d4e5f6g7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Создаем таблицу сессий статистики
    op.create_table(
        'stats_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('guild_id', sa.BigInteger(), nullable=False),
        sa.Column('uploaded_by', sa.BigInteger(), nullable=False),
        sa.Column('session_name', sa.String(length=255), nullable=False),
        sa.Column('session_date', sa.DateTime(), nullable=False),
        sa.Column('image_url', sa.String(length=500), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('total_players', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_stats_sessions_guild_id'), 'stats_sessions', ['guild_id'], unique=False)
    
    # Создаем таблицу общей статистики игроков
    op.create_table(
        'player_stats',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('guild_id', sa.BigInteger(), nullable=False),
        sa.Column('player_name', sa.String(length=255), nullable=False),
        sa.Column('total_kills', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('total_damage', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('sessions_played', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('first_seen', sa.DateTime(), nullable=True),
        sa.Column('last_seen', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_player_stats_guild_id'), 'player_stats', ['guild_id'], unique=False)
    op.create_index(op.f('ix_player_stats_player_name'), 'player_stats', ['player_name'], unique=False)
    
    # Создаем таблицу истории статистики по сессиям
    op.create_table(
        'player_stats_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('player_id', sa.Integer(), nullable=False),
        sa.Column('player_name', sa.String(length=255), nullable=False),
        sa.Column('team', sa.String(length=100), nullable=True),
        sa.Column('kills', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('accuracy', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('headshot_rate', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('damage', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['player_id'], ['player_stats.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['session_id'], ['stats_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )


def downgrade() -> None:
    op.drop_table('player_stats_history')
    op.drop_table('player_stats')
    op.drop_table('stats_sessions')
