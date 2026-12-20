"""Store scanner recommendations and grant the runtime role required access."""
from alembic import op
import sqlalchemy as sa

revision = "0008_finding_recommendations_and_runtime_grants"
down_revision = "0007_report_pdf_storage"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("vulnerabilities", sa.Column("remediation_recommendation", sa.String(4000), server_default="", nullable=False))
    op.execute("""DO $grant$ BEGIN
      IF EXISTS(SELECT FROM pg_roles WHERE rolname='arena_api') THEN
        GRANT SELECT,INSERT,UPDATE ON vulnerabilities TO arena_api;
        GRANT SELECT,INSERT ON evidence TO arena_api;
      END IF;
    END; $grant$;""")


def downgrade():
    op.execute("""DO $grant$ BEGIN
      IF EXISTS(SELECT FROM pg_roles WHERE rolname='arena_api') THEN
        REVOKE SELECT,INSERT,UPDATE ON vulnerabilities FROM arena_api;
        REVOKE SELECT,INSERT ON evidence FROM arena_api;
      END IF;
    END; $grant$;""")
    op.drop_column("vulnerabilities", "remediation_recommendation")
