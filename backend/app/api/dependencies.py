from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import read_token, unauthorized
from app.database.session import get_db
from app.models import LoginSession, Membership

DB = Annotated[Session, Depends(get_db)]
bearer = HTTPBearer(auto_error=False)


def current_session(db: DB, auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if auth is None:
        raise unauthorized()
    user_id, session_id = read_token(auth.credentials)
    session = db.scalar(select(LoginSession).where(
        LoginSession.id == session_id, LoginSession.user_id == user_id,
        LoginSession.revoked_at.is_(None), LoginSession.expires_at > func.now()))
    if session is None or not session.user.active:
        raise unauthorized()
    return session


Current = Annotated[LoginSession, Depends(current_session)]


def membership(workspace_id: UUID, current: Current, db: DB):
    member = db.scalar(select(Membership).where(
        Membership.workspace_id == workspace_id, Membership.user_id == current.user_id))
    if member is None:
        raise HTTPException(404, "Workspace not found")
    return member


def roles(*allowed):
    def permitted(member: Annotated[Membership, Depends(membership)]):
        if member.role.name not in allowed:
            raise HTTPException(403, "Insufficient workspace permissions")
        return member
    return permitted


Member = Annotated[Membership, Depends(membership)]
Owner = Annotated[Membership, Depends(roles("owner"))]
Analyst = Annotated[Membership, Depends(roles("owner", "analyst"))]
