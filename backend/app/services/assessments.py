from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import AuditEvent, Membership
from app.repositories.assessments import get_assessment


def close_assessment(db: Session, member: Membership, assessment_id: UUID):
    assessment = get_assessment(db, member.workspace_id, assessment_id, lock=True)
    if assessment.closed_at is None:
        assessment.closed_by = member.user_id
        assessment.closed_at = datetime.now(UTC)
        db.add(AuditEvent(workspace_id=member.workspace_id, actor_id=member.user_id,
                          entity_id=assessment.id, action="assessment.closed"))
    db.commit()
    return assessment
