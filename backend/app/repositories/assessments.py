from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, contains_eager

from app.models import Assessment, AssessmentScope, Target


def workspace_assessments(workspace_id: UUID):
    # Historical assessments remain visible when the target or grant is retired.
    return (select(Assessment)
            .join(Assessment.scope)
            .join(AssessmentScope.target)
            .where(Target.workspace_id == workspace_id))


def assessment_page(db: Session, workspace_id: UUID, offset: int, limit: int):
    query = workspace_assessments(workspace_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.options(contains_eager(Assessment.scope))
                      .order_by(Assessment.created_at, Assessment.id).offset(offset).limit(limit))
    return {"items": list(rows), "offset": offset, "limit": limit, "total": total}


def get_assessment(db: Session, workspace_id: UUID, assessment_id: UUID, *, lock=False):
    query = (workspace_assessments(workspace_id)
             .where(Assessment.id == assessment_id).options(contains_eager(Assessment.scope)))
    if lock:
        query = query.with_for_update(of=Assessment)
    assessment = db.scalar(query)
    if assessment is None:
        raise HTTPException(404, "Assessment not found")
    return assessment
