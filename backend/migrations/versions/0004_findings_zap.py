"""Store normalized passive scanner findings and workflow status."""
from alembic import op
import sqlalchemy as sa
revision="0004_findings_zap"
down_revision="0003_ai_analysis_history"
branch_labels=None
depends_on=None

def upgrade():
    op.add_column("vulnerabilities",sa.Column("description",sa.String(5000),server_default="",nullable=False))
    op.add_column("vulnerabilities",sa.Column("cvss_score",sa.Float()))
    op.add_column("vulnerabilities",sa.Column("owasp_category",sa.String(100)))
    op.add_column("vulnerabilities",sa.Column("cwe",sa.String(30)))
    op.add_column("vulnerabilities",sa.Column("affected_endpoint",sa.String(820),server_default="",nullable=False))
    op.add_column("vulnerabilities",sa.Column("verification_status",sa.String(24),server_default="new",nullable=False))
    op.add_column("vulnerabilities",sa.Column("remediation_status",sa.String(24),server_default="open",nullable=False))
    op.add_column("vulnerabilities",sa.Column("fingerprint",sa.String(64),server_default="",nullable=False))
    op.add_column("vulnerabilities",sa.Column("scanner_ref",sa.String(100)))
    op.create_unique_constraint("uq_vulnerabilities_assessment_fingerprint","vulnerabilities",["assessment_id","fingerprint"])

def downgrade():
    op.drop_constraint("uq_vulnerabilities_assessment_fingerprint","vulnerabilities",type_="unique")
    for c in ("scanner_ref","fingerprint","remediation_status","verification_status","affected_endpoint","cwe","owasp_category","cvss_score","description"):
        op.drop_column("vulnerabilities",c)
