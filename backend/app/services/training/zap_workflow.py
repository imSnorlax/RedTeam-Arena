"""Scope checked passive scan orchestration for registered training targets."""
import json
from datetime import UTC, datetime
from threading import Lock
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import vulnarena_settings
from app.database.session import engine
from app.models import Assessment, AssessmentScope, AuditEvent, Target, TrainingIntegration, ZapScan
from app.services.findings import import_zap_report
from app.services.training.vulnarena import TrainingProviderError, VulnArenaProvider
from app.services.zap import ZapClient, ZapError
from app.utils.scope import endpoint

_scan_lock = Lock()


def _authorized(db: Session, assessment_id: UUID, workspace_id: UUID, endpoint_url: str):
    row = db.execute(select(Assessment, AssessmentScope, Target).join(
        AssessmentScope, Assessment.scope_id == AssessmentScope.id).join(
        Target, AssessmentScope.target_id == Target.id).where(
        Assessment.id == assessment_id, Target.workspace_id == workspace_id
    )).first()
    if not row:
        raise HTTPException(404, "Assessment not found")
    assessment, scope, target = row
    try:
        origin, path = endpoint(endpoint_url)
    except ValueError:
        raise HTTPException(422, "A complete authorized endpoint URL is required") from None
    now = datetime.now(UTC)
    if (target.status != "active" or target.environment != "training"
            or target.base_url != vulnarena_settings()["target_origin"]
            or scope.method != "GET" or scope.origin != target.base_url or origin != scope.origin or path != scope.path
            or scope.revoked_at is not None
            or scope.valid_from.replace(tzinfo=UTC) > now
            or scope.valid_until.replace(tzinfo=UTC) <= now or assessment.closed_at):
        raise HTTPException(403, "Passive scans require a current, open GET grant for the registered VulnArena endpoint")
    integration = db.scalar(select(TrainingIntegration).where(TrainingIntegration.target_id == target.id))
    if integration is None or integration.status != "ready":
        raise HTTPException(409, "Synchronize and verify the registered VulnArena target before scanning")
    return assessment, scope, target


def _workspace_of(db: Session, assessment_id: UUID):
    return db.scalar(select(Target.workspace_id).join(
        AssessmentScope, AssessmentScope.target_id == Target.id).join(
        Assessment, Assessment.scope_id == AssessmentScope.id).where(
        Assessment.id == assessment_id))
def start(db: Session, member, assessment_id: UUID, endpoint_url: str, background_tasks):
    assessment, scope, target = _authorized(db, assessment_id, member.workspace_id, endpoint_url)
    if not scope.path:
        raise HTTPException(422, "The training scan must be bound to one explicit endpoint path")
    job = ZapScan(assessment_id=assessment.id, target_id=target.id, started_by=member.user_id,
                  status="queued", target_url=endpoint_url)
    db.add(job)
    db.add(AuditEvent(workspace_id=member.workspace_id, actor_id=member.user_id,
                      entity_id=job.id, action="zapscan.queued"))
    db.commit()
    db.refresh(job)
    background_tasks.add_task(run, job.id)
    return job


def authorize_request(db: Session, member, assessment_id: UUID, endpoint_url: str):
    _authorized(db, assessment_id, member.workspace_id, endpoint_url)


def run(scan_id: UUID):
    # One isolated scanner session is shared by this deployment; serialize jobs.
    with _scan_lock:
        with Session(engine(), expire_on_commit=False) as db:
            scan = db.get(ZapScan, scan_id)
            if scan is None or scan.status != "queued":
                return
            try:
                assessment, scope, target = _authorized_for_scan(db, scan)
                scan.status = "running"
                scan.started_at = datetime.now(UTC)
                db.commit()

                provider = VulnArenaProvider()
                try:
                    health = provider.health()
                finally:
                    provider.close()
                if not health.get("healthy"):
                    raise TrainingProviderError("VulnArena is not healthy; scan was not run.")

                scanner = ZapClient()
                try:
                    result = scanner.scan_one_get(scan.target_url)
                finally:
                    scanner.close()

                # Convert the live alerts response to the same normalized parser used for imports.
                payload = {"site": [{"name": scan.target_url, "alerts": result["alerts"]}]}
                owner = type("ScanActor", (), {"user_id": scan.started_by})()
                imported = import_zap_report(db, owner, assessment.id, "live-zap.json",
                                             json.dumps(payload).encode())
                scan.findings_imported = imported["created"] + imported["updated"]
                scan.zap_version = result["version"]
                scan.status = "complete"
                scan.completed_at = datetime.now(UTC)
                scan.error_message = None
                workspace = _workspace_of(db, assessment.id)
                if workspace:
                    db.add(AuditEvent(workspace_id=workspace, actor_id=scan.started_by,
                                      entity_id=scan.id, action="zapscan.completed"))
                db.commit()
            except Exception as exc:
                db.rollback()
                scan = db.get(ZapScan, scan_id)
                if scan:
                    scan.status = "failed"
                    scan.completed_at = datetime.now(UTC)
                    if isinstance(exc, HTTPException):
                        scan.error_message = str(exc.detail)[:500]
                    elif isinstance(exc, (ZapError, TrainingProviderError)):
                        scan.error_message = str(exc)[:500]
                    else:
                        scan.error_message = "The passive scan workflow failed; inspect service logs for request ID."
                workspace = _workspace_of(db, scan.assessment_id)
                if workspace:
                    db.add(AuditEvent(workspace_id=workspace, actor_id=scan.started_by,
                                      entity_id=scan.id, action="zapscan.failed"))
                db.commit()


def _authorized_for_scan(db: Session, scan: ZapScan):
    row = db.execute(select(Assessment, AssessmentScope, Target).join(
        AssessmentScope, Assessment.scope_id == AssessmentScope.id).join(
        Target, AssessmentScope.target_id == Target.id).where(
        Assessment.id == scan.assessment_id, Target.id == scan.target_id
    )).first()
    if not row:
        raise HTTPException(404, "Assessment or target no longer exists")
    assessment, scope, target = row
    try:
        origin, path = endpoint(scan.target_url)
    except ValueError:
        raise HTTPException(422, "Stored scan endpoint is invalid") from None
    now = datetime.now(UTC)
    if (target.status != "active" or target.environment != "training"
            or target.base_url != vulnarena_settings()["target_origin"]
            or scope.method != "GET" or scope.origin != target.base_url or (origin, path) != (scope.origin, scope.path)
            or scope.revoked_at is not None or scope.valid_from.replace(tzinfo=UTC) > now
            or scope.valid_until.replace(tzinfo=UTC) <= now or assessment.closed_at):
        raise HTTPException(403, "The stored authorization is no longer valid")
    integration = db.scalar(select(TrainingIntegration).where(TrainingIntegration.target_id == target.id))
    if integration is None or integration.status != "ready":
        raise HTTPException(409, "The registered training target is not ready")
    return assessment, scope, target


def scan_status(db: Session, member, scan_id: UUID):
    row = db.execute(select(ZapScan).join(Assessment, ZapScan.assessment_id == Assessment.id)
                     .join(AssessmentScope, Assessment.scope_id == AssessmentScope.id)
                     .join(Target, AssessmentScope.target_id == Target.id)
                     .where(ZapScan.id == scan_id, Target.workspace_id == member.workspace_id)).scalars().first()
    if row is None:
        raise HTTPException(404, "ZAP scan not found")
    return row
