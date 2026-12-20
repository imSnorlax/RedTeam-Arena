from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.dependencies import Current, DB, Owner
from app.core.throttle import LoginThrottle
from app.schemas.contracts import Credentials, MemberGrant, Profile, Token
from app.services import identity

router = APIRouter(tags=["Identity"])
throttle = LoginThrottle()


@router.post("/auth/register", status_code=201, response_model=Profile, dependencies=[Depends(throttle.check)])
def register(body: Credentials, db: DB):
    return identity.register(db, body)


@router.post("/auth/login", response_model=Token, dependencies=[Depends(throttle.check)])
def login(body: Credentials, response: Response, db: DB):
    response.headers["Cache-Control"] = "no-store"
    return identity.login(db, body)


@router.post("/auth/logout", status_code=204)
def logout(current: Current, db: DB):
    current.revoked_at = datetime.now(UTC)
    db.commit()
    return Response(status_code=204)


@router.get("/me", response_model=Profile)
def me(current: Current):
    return identity.profile(current.user)


@router.put("/workspaces/{workspace_id}/members/{user_id}", status_code=204)
def grant_role(user_id: UUID, body: MemberGrant, owner: Owner, db: DB):
    identity.grant_role(db, owner, user_id, body.role)
    return Response(status_code=204)


@router.delete("/workspaces/{workspace_id}/members/{user_id}", status_code=204)
def revoke_member(user_id: UUID, owner: Owner, db: DB):
    identity.revoke_membership(db, owner, user_id)
    return Response(status_code=204)
