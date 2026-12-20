from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.dependencies import DB, Member
from app.models import AuditEvent

router = APIRouter(prefix="/workspaces/{workspace_id}/audit", tags=["Audit trail"])


@router.get("")
def list_audit_events(workspace_id: UUID, member: Member, db: DB,
                      offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
                      limit: Annotated[int, Query(ge=1, le=200)] = 50):
    """List this workspace's audit events; access is restricted to its members."""
    base = select(AuditEvent).where(AuditEvent.workspace_id == workspace_id)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.scalars(base.order_by(AuditEvent.created_at.desc(), AuditEvent.id)
                      .offset(offset).limit(limit)).all()
    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "items": [{"created_at": e.created_at, "action": e.action,
                   "actor_id": str(e.actor_id), "entity_id": str(e.entity_id)} for e in rows],
    }
