"""Add analysis conversation history and DeepSeek provider metadata."""
from alembic import op
import sqlalchemy as sa
revision="0003_ai_analysis_history"
down_revision="0002_assessment_closure"
branch_labels=None
depends_on=None

def upgrade():
    op.add_column("ai_analyses",sa.Column("conversation",sa.JSON(),nullable=False,server_default=sa.text("'[]'")))
    op.create_index("ix_ai_analyses_vulnerability_created","ai_analyses",["vulnerability_id","created_at"])
    op.execute("""DO $grant$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname='arena_api') THEN GRANT SELECT, INSERT ON ai_analyses TO arena_api; END IF; END; $grant$;""")

def downgrade():
    op.drop_index("ix_ai_analyses_vulnerability_created",table_name="ai_analyses")
    op.drop_column("ai_analyses","conversation")
