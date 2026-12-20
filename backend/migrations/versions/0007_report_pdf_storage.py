"""Persist generated PDF bytes so report editions remain downloadable."""
from alembic import op
import sqlalchemy as sa

revision = "0007_report_pdf_storage"
down_revision = "0006_reporting"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("reports", sa.Column("pdf_content", sa.LargeBinary(), nullable=True))
    op.execute("""DO $grant$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='arena_api') THEN GRANT SELECT ON reports TO arena_api; END IF; END; $grant$;""")


def downgrade():
    op.drop_column("reports", "pdf_content")
