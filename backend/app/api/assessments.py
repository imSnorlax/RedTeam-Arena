from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.api.dependencies import Analyst, DB, Member
from app.core.security import read_token, unauthorized
from app.models import Assessment, AuditEvent, LoginSession, Membership
from app.repositories.assessments import assessment_page, get_assessment
from app.schemas.contracts import (AssessmentInfo, AssessmentPage, FindingInfo, FindingReview,
                                    ImportSummary)
from app.services.assessments import close_assessment
from app.services.enumeration import stream_enumeration
from app.services.findings import import_zap_report, list_findings, review_finding

router = APIRouter(prefix="/workspaces/{workspace_id}/assessments", tags=["Targets and assessments"])

MAX_REPORT_BYTES = 2_000_000


def _sse_member(workspace_id: UUID, token: Optional[str], db) -> Membership:
    """Resolve membership from a query-param token (SSE cannot send headers)."""
    if not token:
        raise unauthorized()
    user_id, session_id = read_token(token)
    session = db.scalar(
        select(LoginSession).where(
            LoginSession.id == session_id,
            LoginSession.user_id == user_id,
            LoginSession.revoked_at.is_(None),
            LoginSession.expires_at > func.now(),
        )
    )
    if session is None or not session.user.active:
        raise unauthorized()
    member = db.scalar(
        select(Membership).where(
            Membership.workspace_id == workspace_id,
            Membership.user_id == user_id,
        )
    )
    if member is None:
        raise HTTPException(404, "Workspace not found")
    if member.role.name not in ("owner", "analyst"):
        raise HTTPException(403, "Insufficient workspace permissions")
    return member


@router.get("", response_model=AssessmentPage)
def list_assessments(member: Member, db: DB, offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
                     limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return assessment_page(db, member.workspace_id, offset, limit)


@router.get("/{assessment_id}", response_model=AssessmentInfo)
def read_assessment(assessment_id: UUID, member: Member, db: DB):
    return get_assessment(db, member.workspace_id, assessment_id)


@router.put("/{assessment_id}/closure", response_model=AssessmentInfo)
def record_closure(assessment_id: UUID, member: Analyst, db: DB):
    return close_assessment(db, member, assessment_id)


@router.get("/{assessment_id}/findings", response_model=list[FindingInfo])
def findings(assessment_id: UUID, member: Member, db: DB):
    get_assessment(db, member.workspace_id, assessment_id)
    return list_findings(db, assessment_id)


@router.post("/{assessment_id}/findings/import-zap", response_model=ImportSummary)
def import_report(assessment_id: UUID, member: Analyst, db: DB, report: UploadFile = File(...)):
    """Import one sanitized ZAP Traditional report for an open, authorized assessment."""
    get_assessment(db, member.workspace_id, assessment_id)
    content = report.file.read(MAX_REPORT_BYTES + 1)
    if len(content) > MAX_REPORT_BYTES:
        raise HTTPException(413, "ZAP report exceeds the supported size")
    filename = report.filename or "report.json"
    return import_zap_report(db, member, assessment_id, filename, content)


@router.patch("/{assessment_id}/findings/{finding_id}", response_model=FindingInfo)
def update_finding(assessment_id: UUID, finding_id: UUID, body: FindingReview, member: Analyst, db: DB):
    get_assessment(db, member.workspace_id, assessment_id)
    return review_finding(db, assessment_id, finding_id, body, member)


@router.get("/{assessment_id}/enumerate")
async def enumerate_target(
    workspace_id: UUID,
    assessment_id: UUID,
    db: DB,
    token: Optional[str] = Query(default=None),
):
    """Stream a Gemini-driven analysis of the single authorized training endpoint via SSE."""
    member = _sse_member(workspace_id, token, db)
    return StreamingResponse(
        stream_enumeration(db, member, assessment_id, workspace_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete("/{assessment_id}", status_code=204)
def delete_assessment(assessment_id: UUID, member: Analyst, db: DB):
    """Delete an assessment of the caller's workspace, its dependent records and audit the removal."""
    from app.models import AIAnalysis, Evidence, RemediationRecord, Report, Vulnerability, ZapScan
    from sqlalchemy import delete as sql_delete

    assessment = get_assessment(db, member.workspace_id, assessment_id, lock=True)
    db.execute(sql_delete(Report).where(Report.assessment_id == assessment_id))
    db.execute(sql_delete(ZapScan).where(ZapScan.assessment_id == assessment_id))
    vuln_ids = db.scalars(
        select(Vulnerability.id).where(Vulnerability.assessment_id == assessment_id)
    ).all()
    if vuln_ids:
        db.execute(sql_delete(AIAnalysis).where(AIAnalysis.vulnerability_id.in_(vuln_ids)))
        db.execute(sql_delete(RemediationRecord).where(RemediationRecord.vulnerability_id.in_(vuln_ids)))
        db.execute(sql_delete(Evidence).where(Evidence.vulnerability_id.in_(vuln_ids)))
        db.execute(sql_delete(Vulnerability).where(Vulnerability.assessment_id == assessment_id))
    db.add(AuditEvent(workspace_id=member.workspace_id, actor_id=member.user_id,
                      action="assessment.deleted", entity_id=assessment_id))
    db.delete(assessment)
    db.commit()
