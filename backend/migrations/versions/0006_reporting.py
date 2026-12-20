"""Grant application role report snapshot access."""
from alembic import op
revision="0006_reporting"
down_revision="0005_validation_evidence"
branch_labels=None
depends_on=None
def upgrade():
 op.execute("""DO $grant$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='arena_api') THEN GRANT SELECT,INSERT ON reports TO arena_api; END IF; END; $grant$;""")
def downgrade():
 op.execute("""DO $grant$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='arena_api') THEN REVOKE SELECT,INSERT ON reports FROM arena_api; END IF; END; $grant$;""")
