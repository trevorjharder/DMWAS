"""Backcountry moderation and geographic disclosure

Revision ID: 13bcda031f06
Revises: f2bca9921e45
Create Date: 2026-12-15 21:24:37.302645

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '13bcda031f06'
down_revision = 'f2bca9921e45'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('backcountry_grant',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(length=24), nullable=False),
        sa.CheckConstraint("role IN ('geographic_editor','moderator','stewardship')", name='ck_bc_grant_role'),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'role')
    )
    op.create_table('backcountry_restriction',
        sa.Column('destination_id', sa.Integer(), nullable=False),
        sa.Column('audience', sa.String(length=16), nullable=False),
        sa.Column('suppressed', sa.Boolean(), nullable=False),
        sa.CheckConstraint("audience IN ('public','members','restricted','confidential')", name='ck_bc_restriction_audience'),
        sa.ForeignKeyConstraint(['destination_id'], ['backcountry_destination.id'], ),
        sa.PrimaryKeyConstraint('destination_id')
    )
    op.create_table('backcountry_submission',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('destination_id', sa.Integer(), nullable=False),
        sa.Column('author_id', sa.Integer(), nullable=True),
        sa.Column('assignee_id', sa.Integer(), nullable=True),
        sa.Column('kind', sa.String(length=24), nullable=False),
        sa.Column('state', sa.String(length=24), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('published_number', sa.Integer(), nullable=True),
        sa.Column('unread', sa.Boolean(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('description','access_notes','flag','removal')", name='ck_bc_kind'),
        sa.CheckConstraint("number > 0 AND (published_number IS NULL OR (kind IN ('description','access_notes') AND published_number BETWEEN 1 AND number))", name='ck_bc_published_number'),
        sa.CheckConstraint("state IN ('draft','pending','under_review','changes_requested','approved','rejected','withdrawn','suspended','archived')", name='ck_bc_state'),
        sa.ForeignKeyConstraint(['assignee_id'], ['user.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['author_id'], ['user.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['destination_id'], ['backcountry_destination.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('backcountry_submission', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_backcountry_submission_assignee_id'), ['assignee_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_backcountry_submission_author_id'), ['author_id'], unique=False)
        batch_op.create_index('ix_bc_review_queue', ['kind', 'state', 'updated_at'], unique=False)
        batch_op.create_index('uq_bc_published_field', ['destination_id', 'kind'], unique=True, sqlite_where=sa.text('published_number IS NOT NULL'), postgresql_where=sa.text('published_number IS NOT NULL'))

    op.create_table('backcountry_revision',
        sa.Column('submission_id', sa.Integer(), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('submitted', sa.Boolean(), nullable=False),
        sa.Column('source', sa.String(length=300), nullable=True),
        sa.Column('destination_version', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['submission_id'], ['backcountry_submission.id'], ),
        sa.PrimaryKeyConstraint('submission_id', 'number')
    )
    op.create_table('backcountry_review_event',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('submission_id', sa.Integer(), nullable=True),
        sa.Column('number', sa.Integer(), nullable=True),
        sa.Column('destination_id', sa.Integer(), nullable=True),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=32), nullable=False),
        sa.Column('feedback', sa.Text(), nullable=True),
        sa.Column('internal', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('(submission_id IS NULL) = (number IS NULL)', name='ck_bc_event_revision'),
        sa.ForeignKeyConstraint(['actor_id'], ['user.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['destination_id'], ['backcountry_destination.id'], ),
        sa.ForeignKeyConstraint(['submission_id', 'number'], ['backcountry_revision.submission_id', 'backcountry_revision.number'], ),
        sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('backcountry_review_event', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_backcountry_review_event_destination_id'), ['destination_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_backcountry_review_event_submission_id'), ['submission_id'], unique=False)


def downgrade():
    # Preserve disclosure restrictions even if an older application serves the catalogue.
    op.execute("""UPDATE backcountry_destination SET status = 'restricted', version = version + 1
                  WHERE status = 'published' AND id IN (
                      SELECT destination_id FROM backcountry_restriction
                      WHERE suppressed OR audience <> 'public')""")
    op.drop_table('backcountry_review_event')
    op.drop_table('backcountry_revision')
    op.drop_table('backcountry_submission')
    op.drop_table('backcountry_restriction')
    op.drop_table('backcountry_grant')
