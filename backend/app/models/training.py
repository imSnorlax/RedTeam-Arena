from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, JSON, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Record


class TrainingIntegration(Record):
    __tablename__ = "training_integrations"
    __table_args__ = (
        UniqueConstraint("target_id", name="uq_training_integration_target"),
        CheckConstraint("status IN ('ready','degraded','error')", name="valid_training_status"),
    )

    target_id: Mapped[UUID] = mapped_column(ForeignKey("targets.id"), index=True)
    registered_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    provider: Mapped[str] = mapped_column(String(40), default="vulnarena")
    status: Mapped[str] = mapped_column(String(16), default="error")
    application_info: Mapped[dict] = mapped_column(JSON, default=dict)
    last_error: Mapped[str | None] = mapped_column(String(500))
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reset_generation: Mapped[int | None]
    reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    target: Mapped["Target"] = relationship(back_populates="training_integration")
    scenarios: Mapped[list["TrainingScenario"]] = relationship(
        back_populates="integration", cascade="all, delete-orphan", order_by="TrainingScenario.scenario_id"
    )


class TrainingScenario(Record):
    __tablename__ = "training_scenarios"
    __table_args__ = (
        UniqueConstraint("integration_id", "scenario_id", name="uq_training_scenario_id"),
        CheckConstraint("mode IN ('baseline','remediated','disabled')", name="valid_scenario_mode"),
    )

    integration_id: Mapped[UUID] = mapped_column(ForeignKey("training_integrations.id", ondelete="CASCADE"), index=True)
    scenario_id: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    mode: Mapped[str] = mapped_column(String(20))
    scenario_data: Mapped[dict] = mapped_column(JSON)

    integration: Mapped[TrainingIntegration] = relationship(back_populates="scenarios")


class ZapScan(Record):
    __tablename__ = "zap_scans"
    __table_args__ = (
        CheckConstraint("status IN ('queued','running','complete','failed')", name="valid_zap_scan_status"),
        CheckConstraint("findings_imported >= 0", name="nonnegative_findings_imported"),
        Index("uq_zap_scan_active_target", "target_id", unique=True,
              postgresql_where=text("status IN ('queued','running')"),
              sqlite_where=text("status IN ('queued','running')")),
    )

    assessment_id: Mapped[UUID] = mapped_column(ForeignKey("assessments.id"), index=True)
    target_id: Mapped[UUID] = mapped_column(ForeignKey("targets.id"), index=True)
    started_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(16), default="queued")
    target_url: Mapped[str] = mapped_column(String(820))
    findings_imported: Mapped[int] = mapped_column(default=0)
    zap_version: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(String(500))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    assessment: Mapped["Assessment"] = relationship(back_populates="zap_scans")
