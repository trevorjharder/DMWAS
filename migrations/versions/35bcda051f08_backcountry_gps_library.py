"""Backcountry GPS library

Revision ID: 35bcda051f08
Revises: 24bcda041f07
Create Date: 2026-12-15 22:38:24.408898

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '35bcda051f08'
down_revision = '24bcda041f07'
branch_labels = None
depends_on = None


def scope(gps):
    kinds = "'description','access_notes','flag','removal','trip','photo','comment','trip_flag'"
    publishable = "'description','access_notes','trip','photo','comment'"
    if gps:
        kinds += ",'route','track','gps_flag'"
        publishable += ",'route','track'"
    with op.batch_alter_table("backcountry_submission") as batch:
        batch.drop_constraint("ck_bc_kind", type_="check")
        batch.drop_constraint("ck_bc_published_number", type_="check")
        batch.create_check_constraint("ck_bc_kind", f"kind IN ({kinds})")
        batch.create_check_constraint("ck_bc_published_number",
            f"number > 0 AND (published_number IS NULL OR (kind IN ({publishable}) "
            "AND published_number BETWEEN 1 AND number))")


def upgrade():
    scope(True)
    op.create_table('backcountry_route',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.Column('travel', sa.String(length=24), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('merged_into', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['id'], ['backcountry_submission.id'], ),
        sa.ForeignKeyConstraint(['merged_into'], ['backcountry_route.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('backcountry_approach',
        sa.Column('route_id', sa.Integer(), nullable=False),
        sa.Column('road_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['road_id'], ['backcountry_route.id'], ),
        sa.ForeignKeyConstraint(['route_id'], ['backcountry_route.id'], ),
        sa.PrimaryKeyConstraint('route_id', 'road_id')
    )
    op.create_table('backcountry_route_peak',
        sa.Column('route_id', sa.Integer(), nullable=False),
        sa.Column('destination_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['destination_id'], ['backcountry_destination.id'], ),
        sa.ForeignKeyConstraint(['route_id'], ['backcountry_route.id'], ),
        sa.PrimaryKeyConstraint('route_id', 'destination_id')
    )
    op.create_table('backcountry_route_save',
        sa.Column('route_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['route_id'], ['backcountry_route.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('route_id', 'user_id')
    )
    op.create_table('backcountry_track',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('route_id', sa.Integer(), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=True),
        sa.Column('submission_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('object_key', sa.String(length=64), nullable=False),
        sa.Column('origin', sa.String(length=16), nullable=True),
        sa.Column('credit', sa.String(length=120), nullable=True),
        sa.Column('day', sa.Date(), nullable=True),
        sa.Column('stats', sa.JSON(), nullable=False),
        sa.Column('preview', sa.JSON(), nullable=False),
        sa.Column('west', sa.Float(), nullable=False),
        sa.Column('south', sa.Float(), nullable=False),
        sa.Column('east', sa.Float(), nullable=False),
        sa.Column('north', sa.Float(), nullable=False),
        sa.Column('representative', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['owner_id'], ['user.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['route_id'], ['backcountry_route.id'], ),
        sa.ForeignKeyConstraint(['submission_id'], ['backcountry_submission.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('object_key'),
        sa.UniqueConstraint('submission_id')
    )
    with op.batch_alter_table('backcountry_track', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_backcountry_track_owner_id'), ['owner_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_backcountry_track_route_id'), ['route_id'], unique=False)
        batch_op.create_index('ix_bc_track_bounds', ['west', 'south', 'east', 'north'], unique=False)
        batch_op.create_index('uq_bc_representative', ['route_id'], unique=True, sqlite_where=sa.text('representative'), postgresql_where=sa.text('representative'))

    op.create_table('backcountry_route_flag',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('route_id', sa.Integer(), nullable=False),
        sa.Column('track_id', sa.String(length=32), nullable=True),
        sa.ForeignKeyConstraint(['id'], ['backcountry_submission.id'], ),
        sa.ForeignKeyConstraint(['route_id'], ['backcountry_route.id'], ),
        sa.ForeignKeyConstraint(['track_id'], ['backcountry_track.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('backcountry_route_report',
        sa.Column('edition_id', sa.Integer(), nullable=False),
        sa.Column('route_id', sa.Integer(), nullable=False),
        sa.Column('track_id', sa.String(length=32), nullable=True),
        sa.ForeignKeyConstraint(['edition_id'], ['backcountry_report_edition.id'], ),
        sa.ForeignKeyConstraint(['route_id'], ['backcountry_route.id'], ),
        sa.ForeignKeyConstraint(['track_id'], ['backcountry_track.id'], ),
        sa.PrimaryKeyConstraint('edition_id', 'route_id')
    )


def downgrade():
    op.drop_table('backcountry_route_report')
    op.drop_table('backcountry_route_flag')
    with op.batch_alter_table('backcountry_track', schema=None) as batch_op:
        batch_op.drop_index('uq_bc_representative', sqlite_where=sa.text('representative'), postgresql_where=sa.text('representative'))
        batch_op.drop_index('ix_bc_track_bounds')
        batch_op.drop_index(batch_op.f('ix_backcountry_track_route_id'))
        batch_op.drop_index(batch_op.f('ix_backcountry_track_owner_id'))

    op.drop_table('backcountry_track')
    op.drop_table('backcountry_route_save')
    op.drop_table('backcountry_route_peak')
    op.drop_table('backcountry_approach')
    op.drop_table('backcountry_route')
    ids = "SELECT id FROM backcountry_submission WHERE kind IN ('route','track','gps_flag')"
    op.execute(f"DELETE FROM backcountry_review_event WHERE submission_id IN ({ids})")
    op.execute(f"DELETE FROM backcountry_revision WHERE submission_id IN ({ids})")
    op.execute(f"DELETE FROM backcountry_submission WHERE id IN ({ids})")
    scope(False)
