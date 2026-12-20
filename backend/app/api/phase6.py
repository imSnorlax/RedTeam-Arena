from uuid import UUID
from fastapi import APIRouter,Response,HTTPException
from sqlalchemy import select
from app.models import Report,RemediationRecord,Vulnerability
from app.api.dependencies import Analyst,DB,Member
from app.schemas.phase6 import ValidationInput,ComparisonInput
from app.services.phase6 import analytics,compare,pdf_report,validate
router=APIRouter(prefix="/workspaces/{workspace_id}",tags=["Reporting and validation"])
@router.get("/analytics")
def read_analytics(member:Member,db:DB): return analytics(db,member.workspace_id)
@router.post("/assessments/{assessment_id}/findings/{finding_id}/validations")
def add_validation(assessment_id:UUID,finding_id:UUID,body:ValidationInput,member:Analyst,db:DB):
 r=validate(db,member,assessment_id,finding_id,body);return {"id":str(r.id),"verdict":r.verdict,"created_at":r.created_at}
@router.get("/assessments/{assessment_id}/findings/{finding_id}/validations")
def validation_history(assessment_id:UUID,finding_id:UUID,member:Member,db:DB):
 from app.repositories.assessments import get_assessment
 get_assessment(db,member.workspace_id,assessment_id)
 finding=db.scalar(select(Vulnerability).where(Vulnerability.id==finding_id,Vulnerability.assessment_id==assessment_id))
 if not finding: raise HTTPException(404,"Finding not found")
 rows=db.scalars(select(RemediationRecord).where(RemediationRecord.vulnerability_id==finding_id).order_by(RemediationRecord.created_at.desc())).all()
 return [{"id":str(x.id),"verdict":x.verdict,"expected":x.expected,"observed":x.observed,"evidence":x.evidence,"reviewed_by":str(x.reviewed_by),"created_at":x.created_at} for x in rows]
@router.post("/assessments/compare")
def compare_assessments(body:ComparisonInput,member:Member,db:DB): return compare(db,member.workspace_id,body.original_assessment_id,body.subsequent_assessment_id)
@router.get("/assessments/{assessment_id}/report.pdf")
def report(assessment_id:UUID,member:Analyst,db:DB):
 content,edition=pdf_report(db,member,assessment_id)
 return Response(content,media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="arena-assessment-{assessment_id}-edition-{edition}.pdf"'})
@router.get("/reports")
def reports(member:Member,db:DB):
 from app.repositories.assessments import workspace_assessments
 ids=[x.id for x in db.scalars(workspace_assessments(member.workspace_id)).all()]
 if not ids:return []
 return [{"id":str(r.id),"assessment_id":str(r.assessment_id),"edition":r.edition,"created_at":r.created_at,"target":r.snapshot.get("target"),"pdf_available":r.pdf_content is not None} for r in db.scalars(select(Report).where(Report.assessment_id.in_(ids)).order_by(Report.created_at.desc())).all()]
@router.get("/reports/{report_id}/download")
def download_report(report_id:UUID,member:Member,db:DB):
 from app.repositories.assessments import workspace_assessments
 ids=[x.id for x in db.scalars(workspace_assessments(member.workspace_id)).all()]
 report=db.scalar(select(Report).where(Report.id==report_id,Report.assessment_id.in_(ids))) if ids else None
 if not report:raise HTTPException(404,"Report edition not found")
 if not report.pdf_content:raise HTTPException(410,"This legacy edition has no stored PDF; generate a new edition")
 return Response(report.pdf_content,media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="arena-assessment-{report.assessment_id}-edition-{report.edition}.pdf"'})
