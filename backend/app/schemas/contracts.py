import re
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field,
                      SecretStr, StringConstraints, field_validator, model_validator)

from app.utils.scope import endpoint, exact_path, origin

Method = Literal["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
Environment = Literal["development", "staging", "production", "training"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
RoleName = Literal["owner", "analyst", "viewer"]


def as_utc(value: datetime) -> datetime:
    # PostgreSQL returns an aware instant. The lightweight test database stores UTC.
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


Timestamp = Annotated[datetime, AfterValidator(as_utc)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def valid_text(cls, value):
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError("Text contains a null character")
            value.encode("utf-8")
        return value


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Credentials(Input):
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
    password: SecretStr

    @field_validator("email")
    @classmethod
    def email_address(cls, value):
        value = value.lower()
        if not re.fullmatch(r"[a-z0-9_+%-]+(?:\.[a-z0-9_+%-]+)*@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", value) or len(value.split("@")[0]) > 64:
            raise ValueError("Use a valid ASCII email address")
        return value

    @field_validator("password")
    @classmethod
    def password_length(cls, value):
        password = value.get_secret_value()
        if len(password) < 12 or len(password.encode()) > 72:
            raise ValueError("Password requires at least 12 characters and at most 72 UTF-8 bytes")
        return value


class UserInfo(Output):
    id: UUID
    email: str


class WorkspaceInfo(Output):
    workspace_id: UUID
    role: RoleName


class Profile(UserInfo):
    workspaces: list[WorkspaceInfo]


class MemberGrant(Input):
    role: Literal["analyst", "viewer"]


class Token(Output):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: Timestamp


class EndpointRule(Input):
    method: Method
    path: Annotated[str, AfterValidator(exact_path)]


class ScopeGrant(Input):
    authorization_ref: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    valid_from: AwareDatetime
    valid_until: AwareDatetime
    endpoints: list[EndpointRule] = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def check_grant(self):
        if self.valid_until <= max(self.valid_from, datetime.now(UTC)):
            raise ValueError("Authorization must have a positive window ending in the future")
        if len({(rule.method, rule.path) for rule in self.endpoints}) != len(self.endpoints):
            raise ValueError("Scope contains duplicate endpoints")
        return self


class TargetInput(Input):
    name: Name
    base_url: Annotated[str, Field(max_length=300), AfterValidator(origin)]
    description: str = Field(max_length=2000)
    environment: Environment
    status: Literal["active", "suspended"] = "active"
    authorized_scope: ScopeGrant


class ScopeInfo(Output):
    id: UUID
    method: Method
    path: str
    authorized_by: UUID
    authorization_ref: str
    valid_from: Timestamp
    valid_until: Timestamp


class TargetInfo(Output):
    id: UUID
    workspace_id: UUID
    owner_id: UUID
    name: str
    base_url: str
    description: str
    environment: Environment
    status: Literal["active", "suspended", "archived"]
    created_at: Timestamp
    updated_at: Timestamp
    authorized_scope: list[ScopeInfo]


class TargetPage(Output):
    items: list[TargetInfo]
    offset: int
    limit: int
    total: int


class AssessmentInput(Input):
    purpose: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    method: Method
    endpoint_url: str = Field(max_length=820)

    @field_validator("endpoint_url")
    @classmethod
    def valid_endpoint(cls, value):
        endpoint(value)
        return value


class AssessmentGrant(ScopeInfo):
    target_id: UUID
    origin: str
    revoked_at: Timestamp | None


class AssessmentInfo(Output):
    id: UUID
    scope_id: UUID
    created_by: UUID
    purpose: str
    created_at: Timestamp
    closed_at: Timestamp | None
    closed_by: UUID | None
    scope: AssessmentGrant


class AssessmentPage(Output):
    items: list[AssessmentInfo]
    offset: int
    limit: int
    total: int


class FindingInfo(Output):
    id: UUID
    assessment_id: UUID
    title: str
    description: str
    remediation_recommendation: str
    severity: str
    cvss_score: float | None
    owasp_category: str | None
    cwe: str | None
    affected_endpoint: str
    verification_status: str
    remediation_status: str
    created_at: Timestamp
    evidence: list["EvidenceInfo"] = []

class EvidenceInfo(Output):
    id: UUID
    source: str
    excerpt: str
    created_at: Timestamp

class FindingReview(Input):
    verification_status: Literal["new", "under_review", "confirmed", "false_positive", "in_remediation", "fixed", "reopened"]
    remediation_status: Literal["open", "in_remediation", "fixed"]

class ImportSummary(Output):
    created: int
    updated: int
    duplicates: int
    skipped_out_of_scope: int
    findings: list[FindingInfo]
