from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Target


def get_target(db: Session, workspace_id: UUID, target_id: UUID, *, lock=False):
    query = select(Target).where(Target.id == target_id, Target.workspace_id == workspace_id,
                                 Target.status != "archived")
    if lock:
        query = query.with_for_update()
    target = db.scalar(query)
    if target is None:
        raise HTTPException(404, "Target not found")
    return target


def target_page(db, workspace_id, offset, limit):
    filters = (Target.workspace_id == workspace_id, Target.status != "archived")
    total = db.scalar(select(func.count()).select_from(Target).where(*filters))
    query = (select(Target).where(*filters).options(selectinload(Target.scopes))
             .order_by(Target.created_at, Target.id).offset(offset).limit(limit))
    return {"items": list(db.scalars(query)), "offset": offset, "limit": limit, "total": total}
