"""Persist isolated training-environment integrations and passive ZAP scan jobs."""
from alembic import op
import sqlalchemy as sa

revision = "0009_training_integrations_zap_scans"
down_revision = "0008_finding_recommendations_and_runtime_grants"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "training_integrations",
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("registered_by", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("application_info", sa.JSON(), nullable=False),
        sa.Column("last_error", sa.String(500)),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)),
        sa.Column("last_synced_at", sa.DateTime(timezone=True)),
        sa.Column("reset_generation", sa.Integer()),
        sa.Column("reset_at", sa.DateTime(timezone=True)),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('ready','degraded','error')", name=op.f("ck_training_integrations_valid_training_status")),
        sa.ForeignKeyConstraint(["registered_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("target_id", name="uq_training_integration_target"),
    )
    op.create_index("ix_training_integrations_target_id", "training_integrations", ["target_id"])
    op.create_table(
        "training_scenarios",
        sa.Column("integration_id", sa.Uuid(), nullable=False),
        sa.Column("scenario_id", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("scenario_data", sa.JSON(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["integration_id"], ["training_integrations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("mode IN ('baseline','remediated','disabled')", name=op.f("ck_training_scenarios_valid_scenario_mode")),
        sa.UniqueConstraint("integration_id", "scenario_id", name="uq_training_scenario_id"),
    )
    op.create_index("ix_training_scenarios_integration_id", "training_scenarios", ["integration_id"])
    op.create_table(
        "zap_scans",
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("started_by", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("target_url", sa.String(820), nullable=False),
        sa.Column("findings_imported", sa.Integer(), nullable=False),
        sa.Column("zap_version", sa.String(80)),
        sa.Column("error_message", sa.String(500)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('queued','running','complete','failed')", name=op.f("ck_zap_scans_valid_zap_scan_status")),
        sa.CheckConstraint("findings_imported >= 0", name=op.f("ck_zap_scans_nonnegative_findings_imported")),
        sa.ForeignKeyConstraint(["assessment_id"], ["assessments.id"]),
        sa.ForeignKeyConstraint(["started_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_zap_scans_assessment_id", "zap_scans", ["assessment_id"])
    op.create_index("ix_zap_scans_target_id", "zap_scans", ["target_id"])
    op.create_index("uq_zap_scan_active_target", "zap_scans", ["target_id"], unique=True,
                    postgresql_where=sa.text("status IN ('queued','running')"),
                    sqlite_where=sa.text("status IN ('queued','running')"))
    op.execute("""DO $grant$ BEGIN
      IF EXISTS(SELECT FROM pg_roles WHERE rolname='arena_api') THEN
        GRANT SELECT,INSERT,UPDATE ON training_integrations TO arena_api;
        GRANT SELECT,INSERT,UPDATE,DELETE ON training_scenarios TO arena_api;
        GRANT SELECT,INSERT,UPDATE ON zap_scans TO arena_api;
      END IF;
    END; $grant$;""")


def downgrade():
    op.execute("""DO $grant$ BEGIN
      IF EXISTS(SELECT FROM pg_roles WHERE rolname='arena_api') THEN
        REVOKE SELECT,INSERT,UPDATE ON training_integrations FROM arena_api;
        REVOKE SELECT,INSERT,UPDATE,DELETE ON training_scenarios FROM arena_api;
        REVOKE SELECT,INSERT,UPDATE ON zap_scans FROM arena_api;
      END IF;
    END; $grant$;""")
    op.drop_index("uq_zap_scan_active_target", table_name="zap_scans")
    op.drop_index("ix_zap_scans_target_id", table_name="zap_scans")
    op.drop_index("ix_zap_scans_assessment_id", table_name="zap_scans")
    op.drop_table("zap_scans")
    op.drop_index("ix_training_scenarios_integration_id", table_name="training_scenarios")
    op.drop_table("training_scenarios")
    op.drop_index("ix_training_integrations_target_id", table_name="training_integrations")
    op.drop_table("training_integrations")
