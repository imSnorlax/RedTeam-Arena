from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, JSON, LargeBinary, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Record


class Target(Record):
    __tablename__ = "targets"
    __table_args__ = (
        UniqueConstraint("workspace_id", "base_url"),
        CheckConstraint("status IN ('active','suspended','archived')", name="valid_status"),
        CheckConstraint("environment IN ('development','staging','production','training')", name="valid_environment"),
        Index("ix_targets_workspace_created", "workspace_id", "created_at", "id"),
    )
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id"))
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    base_url: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(String(2000))
    environment: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    scopes: Mapped[list["AssessmentScope"]] = relationship(back_populates="target", order_by="AssessmentScope.path")
    training_integration: Mapped["TrainingIntegration | None"] = relationship(back_populates="target", uselist=False)

    @property
    def authorized_scope(self):
        return [scope for scope in self.scopes if scope.revoked_at is None]


class AssessmentScope(Record):
    __tablename__ = "assessment_scopes"
    __table_args__ = (
        CheckConstraint("valid_until > valid_from", name="positive_window"),
        CheckConstraint("method IN ('GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS')", name="valid_method"),
        Index("uq_current_endpoint", "target_id", "method", "path", unique=True,
              postgresql_where=text("revoked_at IS NULL"), sqlite_where=text("revoked_at IS NULL")),
    )
    target_id: Mapped[UUID] = mapped_column(ForeignKey("targets.id"), index=True)
    authorized_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    origin: Mapped[str] = mapped_column(String(300))
    method: Mapped[str] = mapped_column(String(8))
    path: Mapped[str] = mapped_column(String(512))
    authorization_ref: Mapped[str] = mapped_column(String(200))
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    target: Mapped[Target] = relationship(back_populates="scopes")


class Assessment(Record):
    __tablename__ = "assessments"
    __table_args__ = (
        CheckConstraint("(closed_at IS NULL) = (closed_by IS NULL)", name="closure_pair"),
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    scope_id: Mapped[UUID] = mapped_column(ForeignKey("assessment_scopes.id"), index=True)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    purpose: Mapped[str] = mapped_column(String(500))
    scope: Mapped[AssessmentScope] = relationship()
    zap_scans: Mapped[list["ZapScan"]] = relationship(back_populates="assessment", order_by="ZapScan.created_at.desc()")


class Vulnerability(Record):
    __tablename__ = "vulnerabilities"
    __table_args__ = (CheckConstraint("severity IN ('info','low','medium','high','critical')", name="valid_severity"),
        UniqueConstraint("assessment_id", "fingerprint"),)
    assessment_id: Mapped[UUID] = mapped_column(ForeignKey("assessments.id"), index=True)
    assessment: Mapped[Assessment] = relationship()
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="vulnerability")
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(5000), default="")
    remediation_recommendation: Mapped[str] = mapped_column(String(4000), default="")
    severity: Mapped[str] = mapped_column(String(10))
    cvss_score: Mapped[float | None]
    owasp_category: Mapped[str | None] = mapped_column(String(100))
    cwe: Mapped[str | None] = mapped_column(String(30))
    affected_endpoint: Mapped[str] = mapped_column(String(820), default="")
    verification_status: Mapped[str] = mapped_column(String(24), default="new")
    remediation_status: Mapped[str] = mapped_column(String(24), default="open")
    fingerprint: Mapped[str] = mapped_column(String(64))
    scanner_ref: Mapped[str | None] = mapped_column(String(100))


class Evidence(Record):
    __tablename__ = "evidence"
    vulnerability_id: Mapped[UUID] = mapped_column(ForeignKey("vulnerabilities.id"), index=True)
    vulnerability: Mapped[Vulnerability] = relationship(back_populates="evidence")
    submitted_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    source: Mapped[str] = mapped_column(String(200))
    excerpt: Mapped[str] = mapped_column(String(4000))


class AIAnalysis(Record):
    __tablename__ = "ai_analyses"
    vulnerability_id: Mapped[UUID] = mapped_column(ForeignKey("vulnerabilities.id"), index=True)
    vulnerability: Mapped[Vulnerability] = relationship()
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(40))
    result: Mapped[dict] = mapped_column(JSON)
    conversation: Mapped[list] = mapped_column(JSON, default=list)


class Report(Record):
    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("assessment_id", "edition"), CheckConstraint("edition > 0", name="positive_edition"))
    assessment_id: Mapped[UUID] = mapped_column(ForeignKey("assessments.id"))
    assessment: Mapped[Assessment] = relationship()
    published_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    edition: Mapped[int]
    snapshot: Mapped[dict] = mapped_column(JSON)
    pdf_content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)


class RemediationRecord(Record):
    __tablename__ = "remediation_records"
    __table_args__ = (CheckConstraint("verdict IN ('pass','fail','inconclusive')", name="valid_verdict"),)
    vulnerability_id: Mapped[UUID] = mapped_column(ForeignKey("vulnerabilities.id"), index=True)
    vulnerability: Mapped[Vulnerability] = relationship()
    reviewed_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    verdict: Mapped[str] = mapped_column(String(16))
    expected: Mapped[str] = mapped_column(String(2000))
    observed: Mapped[str] = mapped_column(String(2000))
    evidence: Mapped[str] = mapped_column(String(3000), default="")
