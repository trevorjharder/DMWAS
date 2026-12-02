"""Add private Backcountry ascents and wishlists.

Revision ID: f2bca9921e45
Revises: e1bca7604d12
"""
from alembic import op
import sqlalchemy as sa

revision = "f2bca9921e45"
down_revision = "e1bca7604d12"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('backcountry_ascent_history_share',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('token', sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id'),
        sa.UniqueConstraint('token')
    )
    op.create_table('backcountry_ascent',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('destination_id', sa.Integer(), nullable=False),
        sa.Column('create_key', sa.String(length=32), nullable=False),
        sa.Column('date_precision', sa.String(length=8), nullable=False),
        sa.Column('date_year', sa.Integer(), nullable=True),
        sa.Column('date_month', sa.Integer(), nullable=True),
        sa.Column('date_day', sa.Integer(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('visibility', sa.String(length=12), nullable=False),
        sa.Column('share_token', sa.String(length=32), nullable=True),
        sa.Column('report_later', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.CheckConstraint("(date_precision = 'unknown' AND date_year IS NULL AND date_month IS NULL AND date_day IS NULL) OR (date_precision = 'year' AND date_year IS NOT NULL AND date_month IS NULL AND date_day IS NULL) OR (date_precision = 'month' AND date_year IS NOT NULL AND date_month IS NOT NULL AND date_day IS NULL) OR (date_precision = 'exact' AND date_year IS NOT NULL AND date_month IS NOT NULL AND date_day IS NOT NULL)", name='ck_backcountry_ascent_date_precision'),
        sa.CheckConstraint("(visibility = 'link') = (share_token IS NOT NULL)", name='ck_backcountry_ascent_link'),
        sa.CheckConstraint("visibility IN ('private','link','history')", name='ck_backcountry_ascent_visibility'),
        sa.CheckConstraint('date_year BETWEEN 1 AND 9999 AND date_month BETWEEN 1 AND 12 AND date_day BETWEEN 1 AND 31', name='ck_backcountry_ascent_date_components'),
        sa.ForeignKeyConstraint(['destination_id'], ['backcountry_destination.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('share_token'),
        sa.UniqueConstraint('user_id', 'create_key', name='uq_backcountry_ascent_request')
    )
    op.create_index(op.f('ix_backcountry_ascent_destination_id'), 'backcountry_ascent', ['destination_id'], unique=False)
    op.create_index('ix_backcountry_ascent_owner_date', 'backcountry_ascent', ['user_id', 'date_year', 'date_month', 'date_day', 'id'], unique=False)
    op.create_index('ix_backcountry_ascent_owner_destination', 'backcountry_ascent', ['user_id', 'destination_id'], unique=False)
    op.create_table('backcountry_wishlist_peak',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('destination_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['destination_id'], ['backcountry_destination.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'destination_id')
    )
    op.create_index(op.f('ix_backcountry_wishlist_peak_destination_id'), 'backcountry_wishlist_peak', ['destination_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_backcountry_wishlist_peak_destination_id'), table_name='backcountry_wishlist_peak')
    op.drop_table('backcountry_wishlist_peak')
    op.drop_index('ix_backcountry_ascent_owner_destination', table_name='backcountry_ascent')
    op.drop_index('ix_backcountry_ascent_owner_date', table_name='backcountry_ascent')
    op.drop_index(op.f('ix_backcountry_ascent_destination_id'), table_name='backcountry_ascent')
    op.drop_table('backcountry_ascent')
    op.drop_table('backcountry_ascent_history_share')
