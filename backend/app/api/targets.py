from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.api.dependencies import Analyst, DB, Member, Owner
from app.repositories.targets import get_target, target_page
from app.schemas.contracts import AssessmentInfo, AssessmentInput, TargetInfo, TargetInput, TargetPage
from app.services import targets

router = APIRouter(prefix="/workspaces/{workspace_id}/targets", tags=["Targets and assessments"])


@router.post("", status_code=201, response_model=TargetInfo)
def create_target(body: TargetInput, response: Response, owner: Owner, db: DB):
    response.headers["Cache-Control"] = "no-store"
    return targets.save_target(db, owner, body)


@router.get("", response_model=TargetPage)
def list_targets(member: Member, db: DB, offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
                 limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return target_page(db, member.workspace_id, offset, limit)


@router.get("/{target_id}", response_model=TargetInfo)
def read_target(target_id: UUID, member: Member, db: DB):
    return get_target(db, member.workspace_id, target_id)


@router.put("/{target_id}", response_model=TargetInfo)
def replace_target(target_id: UUID, body: TargetInput, owner: Owner, db: DB):
    return targets.save_target(db, owner, body, target_id)


@router.delete("/{target_id}", status_code=204)
def delete_target(target_id: UUID, owner: Owner, db: DB):
    targets.archive(db, owner, target_id)
    return Response(status_code=204)


@router.post("/{target_id}/assessments", status_code=201, response_model=AssessmentInfo)
def open_assessment(target_id: UUID, body: AssessmentInput, member: Analyst, db: DB):
    return targets.create_assessment(db, member, target_id, body)
