"""Initial identity, target authorization and assessment schema."""
from uuid import UUID

from alembic import op
import sqlalchemy as sa

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("roles",
        sa.Column('name', sa.String(length=16), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("name IN ('owner','analyst','viewer')", name=op.f('ck_roles_valid_role')),
        sa.UniqueConstraint('name', name=op.f('uq_roles_name')),
    )
    op.create_table("users",
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('email', name=op.f('uq_users_email')),
    )
    op.create_table("workspaces",
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table("login_sessions",
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True)),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_login_sessions_user_id')),
    )
    op.create_index('ix_login_sessions_expires_at', 'login_sessions', ['expires_at'])
    op.create_index('ix_login_sessions_user_id', 'login_sessions', ['user_id'])
    op.create_table("memberships",
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('role_id', sa.Uuid(), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name=op.f('fk_memberships_role_id')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_memberships_user_id')),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_memberships_workspace_id')),
        sa.UniqueConstraint('workspace_id', 'user_id', name=op.f('uq_memberships_workspace_id_user_id')),
    )
    op.create_index('ix_memberships_user_id', 'memberships', ['user_id'])
    op.create_table("targets",
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('owner_id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('base_url', sa.String(length=300), nullable=False),
        sa.Column('description', sa.String(length=2000), nullable=False),
        sa.Column('environment', sa.String(length=16), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("environment IN ('development','staging','production','training')", name=op.f('ck_targets_valid_environment')),
        sa.CheckConstraint("status IN ('active','suspended','archived')", name=op.f('ck_targets_valid_status')),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_targets_owner_id')),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_targets_workspace_id')),
        sa.UniqueConstraint('workspace_id', 'base_url', name=op.f('uq_targets_workspace_id_base_url')),
    )
    op.create_index('ix_targets_owner_id', 'targets', ['owner_id'])
    op.create_index('ix_targets_workspace_created', 'targets', ['workspace_id', 'created_at', 'id'])
    op.create_table("assessment_scopes",
        sa.Column('target_id', sa.Uuid(), nullable=False),
        sa.Column('authorized_by', sa.Uuid(), nullable=False),
        sa.Column('origin', sa.String(length=300), nullable=False),
        sa.Column('method', sa.String(length=8), nullable=False),
        sa.Column('path', sa.String(length=512), nullable=False),
        sa.Column('authorization_ref', sa.String(length=200), nullable=False),
        sa.Column('valid_from', sa.DateTime(timezone=True), nullable=False),
        sa.Column('valid_until', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True)),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint('valid_until > valid_from', name=op.f('ck_assessment_scopes_positive_window')),
        sa.CheckConstraint("method IN ('GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS')", name=op.f('ck_assessment_scopes_valid_method')),
        sa.ForeignKeyConstraint(['authorized_by'], ['users.id'], name=op.f('fk_assessment_scopes_authorized_by')),
        sa.ForeignKeyConstraint(['target_id'], ['targets.id'], name=op.f('fk_assessment_scopes_target_id')),
    )
    op.create_index('ix_assessment_scopes_target_id', 'assessment_scopes', ['target_id'])
    op.create_index('uq_current_endpoint', 'assessment_scopes', ['target_id', 'method', 'path'], unique=True, postgresql_where=sa.text('revoked_at IS NULL'), sqlite_where=sa.text('revoked_at IS NULL'))
    op.create_table("assessments",
        sa.Column('scope_id', sa.Uuid(), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column('purpose', sa.String(length=500), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_assessments_created_by')),
        sa.ForeignKeyConstraint(['scope_id'], ['assessment_scopes.id'], name=op.f('fk_assessments_scope_id')),
    )
    op.create_index('ix_assessments_scope_id', 'assessments', ['scope_id'])
    op.create_table("reports",
        sa.Column('assessment_id', sa.Uuid(), nullable=False),
        sa.Column('published_by', sa.Uuid(), nullable=False),
        sa.Column('edition', sa.Integer(), nullable=False),
        sa.Column('snapshot', sa.JSON(), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint('edition > 0', name=op.f('ck_reports_positive_edition')),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], name=op.f('fk_reports_assessment_id')),
        sa.ForeignKeyConstraint(['published_by'], ['users.id'], name=op.f('fk_reports_published_by')),
        sa.UniqueConstraint('assessment_id', 'edition', name=op.f('uq_reports_assessment_id_edition')),
    )
    op.create_table("vulnerabilities",
        sa.Column('assessment_id', sa.Uuid(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('severity', sa.String(length=10), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("severity IN ('info','low','medium','high','critical')", name=op.f('ck_vulnerabilities_valid_severity')),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], name=op.f('fk_vulnerabilities_assessment_id')),
    )
    op.create_index('ix_vulnerabilities_assessment_id', 'vulnerabilities', ['assessment_id'])
    op.create_table("ai_analyses",
        sa.Column('vulnerability_id', sa.Uuid(), nullable=False),
        sa.Column('requested_by', sa.Uuid(), nullable=False),
        sa.Column('model', sa.String(length=100), nullable=False),
        sa.Column('prompt_version', sa.String(length=40), nullable=False),
        sa.Column('result', sa.JSON(), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['requested_by'], ['users.id'], name=op.f('fk_ai_analyses_requested_by')),
        sa.ForeignKeyConstraint(['vulnerability_id'], ['vulnerabilities.id'], name=op.f('fk_ai_analyses_vulnerability_id')),
    )
    op.create_index('ix_ai_analyses_vulnerability_id', 'ai_analyses', ['vulnerability_id'])
    op.create_table("evidence",
        sa.Column('vulnerability_id', sa.Uuid(), nullable=False),
        sa.Column('submitted_by', sa.Uuid(), nullable=False),
        sa.Column('source', sa.String(length=200), nullable=False),
        sa.Column('excerpt', sa.String(length=4000), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['submitted_by'], ['users.id'], name=op.f('fk_evidence_submitted_by')),
        sa.ForeignKeyConstraint(['vulnerability_id'], ['vulnerabilities.id'], name=op.f('fk_evidence_vulnerability_id')),
    )
    op.create_index('ix_evidence_vulnerability_id', 'evidence', ['vulnerability_id'])
    op.create_table("remediation_records",
        sa.Column('vulnerability_id', sa.Uuid(), nullable=False),
        sa.Column('reviewed_by', sa.Uuid(), nullable=False),
        sa.Column('verdict', sa.String(length=16), nullable=False),
        sa.Column('expected', sa.String(length=2000), nullable=False),
        sa.Column('observed', sa.String(length=2000), nullable=False),
        sa.Column('id', sa.Uuid(), primary_key=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("verdict IN ('pass','fail','inconclusive')", name=op.f('ck_remediation_records_valid_verdict')),
        sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], name=op.f('fk_remediation_records_reviewed_by')),
        sa.ForeignKeyConstraint(['vulnerability_id'], ['vulnerabilities.id'], name=op.f('fk_remediation_records_vulnerability_id')),
    )
    op.create_index('ix_remediation_records_vulnerability_id', 'remediation_records', ['vulnerability_id'])
    op.create_table("audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_audit_events_workspace_id", "audit_events", ["workspace_id"])
    roles = sa.table("roles", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))
    op.bulk_insert(roles, [
        {"id": UUID("00000000-0000-0000-0000-000000000001"), "name": "owner"},
        {"id": UUID("00000000-0000-0000-0000-000000000002"), "name": "analyst"},
        {"id": UUID("00000000-0000-0000-0000-000000000003"), "name": "viewer"},
    ])
    # The Compose bootstrap creates arena_api. Standalone installs may supply
    # a different application identity and manage grants independently.
    op.execute("""
        DO $grant$ BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'arena_api') THEN
            GRANT SELECT ON roles TO arena_api;
            GRANT UPDATE (id) ON workspaces TO arena_api;
            GRANT DELETE ON memberships TO arena_api;
            GRANT SELECT, INSERT ON users, workspaces, assessments, audit_events TO arena_api;
            GRANT SELECT, INSERT, UPDATE ON login_sessions, memberships, targets, assessment_scopes TO arena_api;
          END IF;
        END; $grant$;
    """)


def downgrade():
    op.drop_table("audit_events")
    op.drop_table("remediation_records")
    op.drop_table("evidence")
    op.drop_table("ai_analyses")
    op.drop_table("vulnerabilities")
    op.drop_table("reports")
    op.drop_table("assessments")
    op.drop_table("assessment_scopes")
    op.drop_table("targets")
    op.drop_table("memberships")
    op.drop_table("login_sessions")
    op.drop_table("workspaces")
    op.drop_table("users")
    op.drop_table("roles")
