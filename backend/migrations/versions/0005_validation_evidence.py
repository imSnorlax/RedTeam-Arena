"""Store validation evidence with remediation decisions."""
from alembic import op
import sqlalchemy as sa
revision="0005_validation_evidence"
down_revision="0004_findings_zap"
branch_labels=None
depends_on=None
def upgrade():
 op.add_column("remediation_records",sa.Column("evidence",sa.String(3000),server_default="",nullable=False))
 op.execute("""DO $grant$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='arena_api') THEN GRANT SELECT,INSERT ON remediation_records TO arena_api; END IF; END; $grant$;""")
def downgrade(): op.drop_column("remediation_records","evidence")
