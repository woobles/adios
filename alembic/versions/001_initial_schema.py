"""Initial schema

Revision ID: 001
Revises:
Create Date: 2025-02-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create feeds table
    op.create_table(
        'feeds',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('original_url', sa.Text(), nullable=False),
        sa.Column('rehosted_slug', sa.String(64), nullable=False),
        sa.Column('last_polled_at', sa.DateTime(), nullable=True),
        sa.Column('poll_interval_minutes', sa.Integer(), default=60),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('metadata_json', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('original_url'),
        sa.UniqueConstraint('rehosted_slug'),
    )
    op.create_index('ix_feeds_id', 'feeds', ['id'])
    op.create_index('ix_feeds_rehosted_slug', 'feeds', ['rehosted_slug'])
    op.create_index('ix_feeds_is_active', 'feeds', ['is_active'])

    # Create episodes table
    op.create_table(
        'episodes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('feed_id', sa.Integer(), nullable=False),
        sa.Column('guid', sa.String(512), nullable=False),
        sa.Column('title', sa.String(512), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('original_audio_url', sa.Text(), nullable=False),
        sa.Column('processed_audio_path', sa.Text(), nullable=True),
        sa.Column('duration_ms', sa.Integer(), nullable=True),
        sa.Column('processed_duration_ms', sa.Integer(), nullable=True),
        sa.Column('publish_date', sa.DateTime(), nullable=True),
        sa.Column('status', sa.Enum(
            'pending', 'downloading', 'analyzing', 'trimming',
            'completed', 'failed', 'skipped',
            name='episodestatus'
        ), default='pending'),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('transcript_json', sa.JSON(), nullable=True),
        sa.Column('metadata_json', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['feed_id'], ['feeds.id'], ondelete='CASCADE'),
    )
    op.create_index('ix_episodes_id', 'episodes', ['id'])
    op.create_index('ix_episodes_feed_id', 'episodes', ['feed_id'])
    op.create_index('ix_episodes_guid', 'episodes', ['guid'])
    op.create_index('ix_episodes_status', 'episodes', ['status'])

    # Create ad_segments table
    op.create_table(
        'ad_segments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('episode_id', sa.Integer(), nullable=False),
        sa.Column('start_ms', sa.Integer(), nullable=False),
        sa.Column('end_ms', sa.Integer(), nullable=False),
        sa.Column('confidence', sa.Float(), default=0.0),
        sa.Column('ad_type', sa.Enum(
            'host_read', 'dynamic_insert', 'sponsorship', 'promo', 'unknown',
            name='adtype'
        ), default='unknown'),
        sa.Column('transcript_text', sa.Text(), nullable=True),
        sa.Column('sponsor_name', sa.String(255), nullable=True),
        sa.Column('is_manual', sa.Boolean(), default=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['episode_id'], ['episodes.id'], ondelete='CASCADE'),
    )
    op.create_index('ix_ad_segments_id', 'ad_segments', ['id'])
    op.create_index('ix_ad_segments_episode_id', 'ad_segments', ['episode_id'])


def downgrade() -> None:
    op.drop_table('ad_segments')
    op.drop_table('episodes')
    op.drop_table('feeds')
    op.execute('DROP TYPE IF EXISTS episodestatus')
    op.execute('DROP TYPE IF EXISTS adtype')
