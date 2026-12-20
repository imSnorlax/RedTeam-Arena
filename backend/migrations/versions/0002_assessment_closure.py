"""Preserve the time and actor of an assessment closure."""
from alembic import op
import sqlalchemy as sa


revision = "0002_assessment_closure"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("assessments", sa.Column("closed_at", sa.DateTime(timezone=True)))
    op.add_column("assessments", sa.Column("closed_by", sa.Uuid()))
    op.create_foreign_key(op.f("fk_assessments_closed_by"), "assessments", "users", ["closed_by"], ["id"])
    op.create_check_constraint(op.f("ck_assessments_closure_pair"), "assessments",
                               "(closed_at IS NULL) = (closed_by IS NULL)")
    op.execute("""
        DO $grant$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'arena_api') THEN
                GRANT UPDATE (closed_at, closed_by, updated_at) ON assessments TO arena_api;
            END IF;
        END; $grant$;
    """)


def downgrade():
    op.execute("""
        DO $grant$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'arena_api') THEN
                REVOKE UPDATE (closed_at, closed_by, updated_at) ON assessments FROM arena_api;
            END IF;
        END; $grant$;
    """)
    op.drop_constraint(op.f("ck_assessments_closure_pair"), "assessments", type_="check")
    op.drop_constraint(op.f("fk_assessments_closed_by"), "assessments", type_="foreignkey")
    op.drop_column("assessments", "closed_by")
    op.drop_column("assessments", "closed_at")
