"""Add the Backcountry Hub geographic catalogue.

Revision ID: e1bca7604d12
Revises: c09f6a7b8c9d
"""
from alembic import op
import sqlalchemy as sa

revision = "e1bca7604d12"
down_revision = "c09f6a7b8c9d"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('backcountry_region',
        sa.Column('slug', sa.String(length=24), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('boundary_version', sa.String(length=80), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('edit_sequence', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('slug')
    )
    op.create_table('backcountry_destination',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('region_slug', sa.String(length=24), nullable=False),
        sa.Column('slug', sa.String(length=120), nullable=False),
        sa.Column('kind', sa.String(length=24), nullable=False),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.Column('search_name', sa.String(length=320), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('latitude', sa.Float(), nullable=False),
        sa.Column('longitude', sa.Float(), nullable=False),
        sa.Column('elevation_m', sa.Float(), nullable=True),
        sa.Column('prominence_m', sa.Float(), nullable=True),
        sa.Column('isolation_km', sa.Float(), nullable=True),
        sa.Column('range_name', sa.String(length=120), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('access_notes', sa.Text(), nullable=True),
        sa.Column('restrictions', sa.Text(), nullable=True),
        sa.Column('attribution', sa.String(length=300), nullable=True),
        sa.Column('merged_into_id', sa.Integer(), nullable=True),
        sa.Column('public_redirect', sa.Boolean(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("(status = 'merged') = (merged_into_id IS NOT NULL)", name='ck_backcountry_destination_merge'),
        sa.CheckConstraint("status IN ('draft','published','restricted','archived','merged')", name='ck_backcountry_destination_status'),
        sa.CheckConstraint('elevation_m >= 0 AND prominence_m >= 0 AND isolation_km >= 0', name='ck_backcountry_destination_measurements'),
        sa.CheckConstraint('latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180', name='ck_backcountry_destination_coordinates'),
        sa.ForeignKeyConstraint(['merged_into_id'], ['backcountry_destination.id'], ),
        sa.ForeignKeyConstraint(['region_slug'], ['backcountry_region.slug'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug')
    )
    op.create_index(op.f('ix_backcountry_destination_merged_into_id'), 'backcountry_destination', ['merged_into_id'], unique=False)
    op.create_index('ix_backcountry_destination_name', 'backcountry_destination', ['search_name', 'id'], unique=False)
    op.create_index('ix_backcountry_destination_viewport', 'backcountry_destination', ['region_slug', 'kind', 'status', 'latitude', 'longitude'], unique=False)
    op.create_table('backcountry_import_batch',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('source', sa.String(length=80), nullable=False),
        sa.Column('provenance', sa.String(length=300), nullable=False),
        sa.Column('licence', sa.String(length=300), nullable=True),
        sa.Column('checksum', sa.String(length=64), nullable=False),
        sa.Column('boundary_version', sa.String(length=80), nullable=False),
        sa.Column('rows', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('committed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['actor_id'], ['user.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_backcountry_import_batch_actor_id'), 'backcountry_import_batch', ['actor_id'], unique=False)
    op.create_table('backcountry_destination_audit',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('destination_id', sa.Integer(), nullable=True),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=32), nullable=False),
        sa.Column('details', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['user.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['destination_id'], ['backcountry_destination.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_backcountry_destination_audit_actor_id'), 'backcountry_destination_audit', ['actor_id'], unique=False)
    op.create_index(op.f('ix_backcountry_destination_audit_destination_id'), 'backcountry_destination_audit', ['destination_id'], unique=False)
    op.create_table('backcountry_destination_name',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('destination_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.Column('search_name', sa.String(length=320), nullable=False),
        sa.Column('language', sa.String(length=80), nullable=True),
        sa.Column('nation', sa.String(length=120), nullable=True),
        sa.Column('source', sa.String(length=250), nullable=False),
        sa.Column('context', sa.String(length=500), nullable=True),
        sa.Column('public', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['destination_id'], ['backcountry_destination.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('destination_id', 'search_name', name='uq_backcountry_destination_name')
    )
    op.create_index(op.f('ix_backcountry_destination_name_destination_id'), 'backcountry_destination_name', ['destination_id'], unique=False)
    op.create_index('ix_backcountry_destination_name_search', 'backcountry_destination_name', ['search_name', 'public'], unique=False)
    op.create_table('backcountry_destination_source',
        sa.Column('source', sa.String(length=80), nullable=False),
        sa.Column('source_id', sa.String(length=100), nullable=False),
        sa.Column('destination_id', sa.Integer(), nullable=False),
        sa.Column('batch_id', sa.String(length=32), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['batch_id'], ['backcountry_import_batch.id'], ),
        sa.ForeignKeyConstraint(['destination_id'], ['backcountry_destination.id'], ),
        sa.PrimaryKeyConstraint('source', 'source_id')
    )
    op.create_index(op.f('ix_backcountry_destination_source_destination_id'), 'backcountry_destination_source', ['destination_id'], unique=False)

    region = sa.table(
        "backcountry_region", sa.column("slug", sa.String), sa.column("name", sa.String),
        sa.column("boundary_version", sa.String), sa.column("enabled", sa.Boolean),
        sa.column("edit_sequence", sa.Integer),
    )
    op.bulk_insert(region, [{
        "slug": "rdmw", "name": "Regional District of Mount Waddington",
        "boundary_version": "bcgw-rdmw-301-v1", "enabled": True, "edit_sequence": 0,
    }])


def downgrade():
    op.drop_index(op.f('ix_backcountry_destination_source_destination_id'), table_name='backcountry_destination_source')
    op.drop_table('backcountry_destination_source')
    op.drop_index('ix_backcountry_destination_name_search', table_name='backcountry_destination_name')
    op.drop_index(op.f('ix_backcountry_destination_name_destination_id'), table_name='backcountry_destination_name')
    op.drop_table('backcountry_destination_name')
    op.drop_index(op.f('ix_backcountry_destination_audit_destination_id'), table_name='backcountry_destination_audit')
    op.drop_index(op.f('ix_backcountry_destination_audit_actor_id'), table_name='backcountry_destination_audit')
    op.drop_table('backcountry_destination_audit')
    op.drop_index(op.f('ix_backcountry_import_batch_actor_id'), table_name='backcountry_import_batch')
    op.drop_table('backcountry_import_batch')
    op.drop_index('ix_backcountry_destination_viewport', table_name='backcountry_destination')
    op.drop_index('ix_backcountry_destination_name', table_name='backcountry_destination')
    op.drop_index(op.f('ix_backcountry_destination_merged_into_id'), table_name='backcountry_destination')
    op.drop_table('backcountry_destination')
    op.drop_table('backcountry_region')
