"""Backcountry trip reports

Revision ID: 24bcda041f07
Revises: 13bcda031f06
Create Date: 2026-12-15 21:44:15.298801

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '24bcda041f07'
down_revision = '13bcda031f06'
branch_labels = None
depends_on = None


def moderation_types(with_reports):
    kinds = "'description','access_notes','flag','removal'"
    publishable = "'description','access_notes'"
    predicate = "published_number IS NOT NULL"
    if with_reports:
        kinds += ",'trip','photo','comment','trip_flag'"
        publishable += ",'trip','photo','comment'"
        predicate += " AND kind IN ('description','access_notes')"
    with op.batch_alter_table("backcountry_submission") as batch:
        batch.drop_index("uq_bc_published_field")
        batch.drop_constraint("ck_bc_kind", type_="check")
        batch.drop_constraint("ck_bc_published_number", type_="check")
        batch.create_check_constraint("ck_bc_kind", f"kind IN ({kinds})")
        batch.create_check_constraint("ck_bc_published_number",
            f"number > 0 AND (published_number IS NULL OR (kind IN ({publishable}) "
            "AND published_number BETWEEN 1 AND number))")
        batch.create_index("uq_bc_published_field", ["destination_id", "kind"], unique=True,
                           sqlite_where=sa.text(predicate), postgresql_where=sa.text(predicate))


def upgrade():
    moderation_types(True)
    op.create_table('backcountry_report',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('author_id', sa.Integer(), nullable=True),
        sa.Column('submission_id', sa.Integer(), nullable=True),
        sa.Column('draft', sa.JSON(none_as_null=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['author_id'], ['user.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['submission_id'], ['backcountry_submission.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('submission_id')
    )
    with op.batch_alter_table('backcountry_report', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_backcountry_report_author_id'), ['author_id'], unique=False)

    op.create_table('backcountry_report_edition',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('report_id', sa.String(length=32), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=160), nullable=False),
        sa.Column('trip_type', sa.String(length=32), nullable=False),
        sa.Column('start', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=True),
        sa.Column('route', sa.String(length=160), nullable=True),
        sa.Column('details', sa.JSON(), nullable=False),
        sa.CheckConstraint('number > 0 AND (end_date IS NULL OR end_date >= start)', name='ck_bc_trip_dates'),
        sa.ForeignKeyConstraint(['report_id'], ['backcountry_report.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('report_id', 'number', name='uq_bc_report_edition')
    )
    with op.batch_alter_table('backcountry_report_edition', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_backcountry_report_edition_start'), ['start'], unique=False)

    op.create_table('backcountry_report_reaction',
        sa.Column('report_id', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=12), nullable=False),
        sa.CheckConstraint("kind IN ('helpful','bookmark')", name='ck_bc_reaction'),
        sa.ForeignKeyConstraint(['report_id'], ['backcountry_report.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('report_id', 'user_id', 'kind')
    )
    with op.batch_alter_table('backcountry_report_reaction', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_backcountry_report_reaction_user_id'), ['user_id'], unique=False)

    op.create_table('backcountry_report_part',
        sa.Column('submission_id', sa.Integer(), nullable=False),
        sa.Column('edition_id', sa.Integer(), nullable=False),
        sa.Column('parent_id', sa.Integer(), nullable=True),
        sa.Column('object_key', sa.String(length=64), nullable=True),
        sa.Column('size', sa.Integer(), nullable=True),
        sa.Column('credit', sa.String(length=120), nullable=True),
        sa.CheckConstraint('(object_key IS NULL) = (size IS NULL)', name='ck_bc_photo_size'),
        sa.ForeignKeyConstraint(['edition_id'], ['backcountry_report_edition.id'], ),
        sa.ForeignKeyConstraint(['parent_id'], ['backcountry_report_part.submission_id'], ),
        sa.ForeignKeyConstraint(['submission_id'], ['backcountry_submission.id'], ),
        sa.PrimaryKeyConstraint('submission_id'),
        sa.UniqueConstraint('object_key')
    )
    with op.batch_alter_table('backcountry_report_part', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_backcountry_report_part_edition_id'), ['edition_id'], unique=False)

    op.create_table('backcountry_report_peak',
        sa.Column('edition_id', sa.Integer(), nullable=False),
        sa.Column('destination_id', sa.Integer(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('outcome', sa.String(length=32), nullable=False),
        sa.Column('day', sa.Date(), nullable=True),
        sa.CheckConstraint("outcome IN ('Summit reached','Partial','Not reached','Reconnaissance')", name='ck_bc_peak_outcome'),
        sa.ForeignKeyConstraint(['destination_id'], ['backcountry_destination.id'], ),
        sa.ForeignKeyConstraint(['edition_id'], ['backcountry_report_edition.id'], ),
        sa.PrimaryKeyConstraint('edition_id', 'destination_id')
    )
    with op.batch_alter_table('backcountry_report_peak', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_backcountry_report_peak_destination_id'), ['destination_id'], unique=False)


def downgrade():
    op.drop_table("backcountry_report_peak")
    op.drop_table("backcountry_report_part")
    op.drop_table("backcountry_report_reaction")
    op.drop_table("backcountry_report_edition")
    op.drop_table("backcountry_report")
    case_ids = ("SELECT id FROM backcountry_submission "
                "WHERE kind IN ('trip','photo','comment','trip_flag')")
    op.execute(f"DELETE FROM backcountry_review_event WHERE submission_id IN ({case_ids})")
    op.execute(f"DELETE FROM backcountry_revision WHERE submission_id IN ({case_ids})")
    op.execute(f"DELETE FROM backcountry_submission WHERE id IN ({case_ids})")
    moderation_types(False)
