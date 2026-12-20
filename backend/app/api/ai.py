from typing import Annotated
from uuid import UUID
from fastapi import APIRouter
from sqlalchemy import select
from app.api.dependencies import Analyst, DB, Member
from app.models import AIAnalysis
from app.schemas.ai import ChatInput
from app.services.ai import analyze, configured, history

router=APIRouter(prefix="/workspaces/{workspace_id}/assessments/{assessment_id}/findings/{vulnerability_id}/assistant",tags=["AI assistant"])

@router.get("/status")
def status(member: Member):
    from app.core.config import gemini_settings
    key, model = gemini_settings()
    return {"available": bool(key), "provider": "gemini", "model": model}

@router.get("")
def list_history(assessment_id: UUID,vulnerability_id:UUID,member:Member,db:DB):
    result=history(db,member,assessment_id,vulnerability_id)
    result["items"]=[{"id":str(x.id),"created_at":x.created_at,"model":x.model,"result":x.result} for x in result["items"]]
    return result

@router.post("/analyze")
def analyze_finding(assessment_id:UUID,vulnerability_id:UUID,body:ChatInput,member:Analyst,db:DB):
    record=analyze(db,member,assessment_id,vulnerability_id,body.message)
    return {"id":str(record.id),"created_at":record.created_at,"model":record.model,"result":record.result,"human_review_required":True}
