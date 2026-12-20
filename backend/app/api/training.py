from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import Analyst, DB, Member, Owner
from app.models import ZapScan
from app.schemas.phase6 import TrainingRegisterInput, TrainingResetInput, ZapScanInput
from app.services.training import integration
from app.services.training.vulnarena import TrainingProviderError, VulnArenaProvider
from app.services.training.zap_workflow import scan_status, start

router = APIRouter(prefix="/workspaces/{workspace_id}/training", tags=["Training environment"])


def provider_call(method, *args):
    try:
        provider = VulnArenaProvider()
    except TrainingProviderError as exc:
        raise HTTPException(exc.status_code, str(exc)) from None
    try:
        return method(*args, provider)
    finally:
        provider.close()


@router.get("")
def integrations(member: Member, db: DB):
    return integration.list_integrations(db, member.workspace_id)


@router.post("/register", status_code=201)
def register(body: TrainingRegisterInput, owner: Owner, db: DB):
    return provider_call(integration.register, db, owner, body)


@router.post("/{target_id}/check")
def check(target_id: UUID, member: Member, db: DB):
    return provider_call(integration.check, db, member, target_id)


@router.post("/{target_id}/sync")
def sync(target_id: UUID, owner: Owner, db: DB):
    return provider_call(integration.sync, db, owner, target_id)


@router.get("/{target_id}/scenarios/{scenario_id}")
def scenario_detail(target_id: UUID, scenario_id: str, member: Member, db: DB):
    return provider_call(integration.scenario_detail, db, member, target_id, scenario_id)


@router.post("/{target_id}/reset")
def reset(target_id: UUID, body: TrainingResetInput, owner: Owner, db: DB):
    result = provider_call(integration.reset, db, owner, target_id, body)
    return integration.detail(db, result)


@router.post("/assessments/{assessment_id}/zap-scans", status_code=202)
def launch_zap_scan(assessment_id: UUID, body: ZapScanInput, background_tasks: BackgroundTasks,
                    analyst: Analyst, db: DB):
    # Authorize the exact GET endpoint before contacting the scanner API.
    from app.services.training.zap_workflow import authorize_request
    authorize_request(db, analyst, assessment_id, body.endpoint_url)
    from app.services.zap import ZapClient, ZapError
    # Fail before queuing if ZAP credentials/service are unavailable. The worker
    # still checks service health and scope again immediately before the request.
    scanner = None
    try:
        scanner = ZapClient()
        scanner.version()
    except ZapError as exc:
        raise HTTPException(503, f"ZAP is unavailable: {exc}") from None
    finally:
        if scanner:
            scanner.close()
    try:
        job = start(db, analyst, assessment_id, body.endpoint_url, background_tasks)
    except IntegrityError:
        raise HTTPException(409, "A passive scan is already queued or running for this target") from None
    return _scan_info(job)


@router.get("/zap-scans/{scan_id}")
def read_zap_scan(scan_id: UUID, member: Member, db: DB):
    return _scan_info(scan_status(db, member, scan_id))


def _scan_info(scan: ZapScan):
    return {"id": str(scan.id), "assessment_id": str(scan.assessment_id), "target_id": str(scan.target_id),
            "status": scan.status, "target_url": scan.target_url, "findings_imported": scan.findings_imported,
            "zap_version": scan.zap_version, "error_message": scan.error_message,
            "started_at": scan.started_at, "completed_at": scan.completed_at,
            "created_at": scan.created_at}
