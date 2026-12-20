from datetime import UTC, datetime
from functools import lru_cache
import secrets

from fastapi import HTTPException
from sqlalchemy import select

from app.core.security import SESSION_LIFETIME, hash_password, issue_token, unauthorized, verify_password
from app.models import AuditEvent, LoginSession, Membership, Role, User, Workspace


def profile(user):
    return {"id": user.id, "email": user.email, "workspaces": [
        {"workspace_id": m.workspace_id, "role": m.role.name} for m in user.memberships]}


def register(db, credentials):
    user = User(email=credentials.email, password_hash=hash_password(credentials.password.get_secret_value()))
    workspace = Workspace(name="Personal workspace")
    owner_role = db.scalars(select(Role).where(Role.name == "owner")).one()
    db.add(Membership(user=user, workspace=workspace, role=owner_role))
    db.flush()
    db.add(AuditEvent(workspace_id=workspace.id, actor_id=user.id, action="workspace.created", entity_id=workspace.id))
    db.commit()
    return profile(user)


@lru_cache
def dummy_hash():
    return hash_password(secrets.token_urlsafe(32))


def login(db, credentials):
    user = db.scalar(select(User).where(User.email == credentials.email))
    digest = user.password_hash if user else dummy_hash()
    if not verify_password(credentials.password.get_secret_value(), digest) or user is None or not user.active:
        raise unauthorized()
    expires = datetime.now(UTC) + SESSION_LIFETIME
    session = LoginSession(user_id=user.id, expires_at=expires)
    db.add(session)
    db.flush()
    token = issue_token(user.id, session.id, expires)
    db.commit()
    return {"access_token": token, "expires_at": expires}


def grant_role(db, owner, user_id, role_name):
    workspace_id = owner.workspace_id
    db.scalar(select(Workspace).where(Workspace.id == workspace_id).with_for_update())
    if db.get(User, user_id) is None:
        raise HTTPException(404, "User not found")
    member = db.scalar(select(Membership).where(Membership.workspace_id == workspace_id, Membership.user_id == user_id))
    if member is not None and member.role.name == "owner":
        raise HTTPException(409, "The workspace owner role is protected")
    role = db.scalars(select(Role).where(Role.name == role_name)).one()
    if member is None:
        db.add(Membership(workspace_id=workspace_id, user_id=user_id, role=role))
    else:
        member.role = role
    db.add(AuditEvent(workspace_id=workspace_id, actor_id=owner.user_id, action=f"membership.{role_name}", entity_id=user_id))
    db.commit()


def revoke_membership(db, owner, user_id):
    workspace_id = owner.workspace_id
    db.scalar(select(Workspace).where(Workspace.id == workspace_id).with_for_update())
    member = db.scalar(select(Membership).where(Membership.workspace_id == workspace_id, Membership.user_id == user_id))
    if member is None:
        raise HTTPException(404, "Member not found")
    if member.role.name == "owner":
        raise HTTPException(409, "The workspace owner role is protected")
    db.add(AuditEvent(workspace_id=workspace_id, actor_id=owner.user_id, action="membership.revoked", entity_id=user_id))
    db.delete(member)
    db.commit()
