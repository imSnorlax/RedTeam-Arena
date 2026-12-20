from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select

from app.models import Assessment, AssessmentScope, AuditEvent, Target
from app.repositories.targets import get_target
from app.schemas.contracts import as_utc
from app.utils.scope import endpoint


def apply_grant(db, target, grant, actor_id):
    current = target.authorized_scope
    rules = {(rule.method, rule.path) for rule in grant.endpoints}
    if rules == {(s.method, s.path) for s in current} and all(
        s.origin == target.base_url and s.authorization_ref == grant.authorization_ref
        and as_utc(s.valid_from) == grant.valid_from
        and as_utc(s.valid_until) == grant.valid_until for s in current
    ):
        return
    for scope in current:
        scope.revoked_at = datetime.now(UTC)
    # Free the active-endpoint unique keys before inserting replacement grants.
    db.flush()
    for rule in grant.endpoints:
        target.scopes.append(AssessmentScope(
            authorized_by=actor_id, origin=target.base_url, method=rule.method, path=rule.path,
            authorization_ref=grant.authorization_ref,
            valid_from=grant.valid_from.astimezone(UTC), valid_until=grant.valid_until.astimezone(UTC)))


def save_target(db, owner, body, target_id=None):
    if target_id is None:
        target = Target(workspace_id=owner.workspace_id, owner_id=owner.user_id)
        db.add(target)
    else:
        target = get_target(db, owner.workspace_id, target_id, lock=True)
        if target.base_url != body.base_url and db.scalar(
            select(Assessment.id).join(AssessmentScope).where(AssessmentScope.target_id == target.id).limit(1)
        ):
            raise HTTPException(409, "An assessed target retains its original origin")
    for key in ("name", "base_url", "description", "environment", "status"):
        setattr(target, key, getattr(body, key))
    apply_grant(db, target, body.authorized_scope, owner.user_id)
    db.add(AuditEvent(workspace_id=owner.workspace_id, actor_id=owner.user_id, entity_id=target.id,
                      action="target.created" if target_id is None else "target.replaced"))
    db.add(AuditEvent(workspace_id=owner.workspace_id, actor_id=owner.user_id, entity_id=target.id,
                      action="target.scope.updated"))
    target.updated_at = datetime.now(UTC)
    db.commit()
    return target


def archive(db, owner, target_id):
    target = get_target(db, owner.workspace_id, target_id, lock=True)
    target.status = "archived"
    for scope in target.authorized_scope:
        scope.revoked_at = datetime.now(UTC)
    db.add(AuditEvent(workspace_id=owner.workspace_id, actor_id=owner.user_id, entity_id=target.id, action="target.archived"))
    db.commit()


def create_assessment(db, member, target_id, body):
    target = get_target(db, member.workspace_id, target_id, lock=True)
    origin, path = endpoint(body.endpoint_url)
    if target.status != "active" or origin != target.base_url:
        raise HTTPException(403, "Endpoint is outside active authorization")
    # Compute the instant after acquiring the same lock used for scope replacements.
    now = datetime.now(UTC)
    scope = db.scalar(select(AssessmentScope).where(
        AssessmentScope.target_id == target.id, AssessmentScope.origin == origin,
        AssessmentScope.method == body.method, AssessmentScope.path == path,
        AssessmentScope.revoked_at.is_(None), AssessmentScope.valid_from <= now,
        AssessmentScope.valid_until > now))
    if scope is None:
        raise HTTPException(403, "Endpoint is outside active authorization")
    assessment = Assessment(scope_id=scope.id, created_by=member.user_id, purpose=body.purpose)
    db.add(assessment)
    db.flush()
    db.add(AuditEvent(workspace_id=member.workspace_id, actor_id=member.user_id, entity_id=assessment.id,
                      action="assessment.created"))
    db.commit()
    return assessment
