from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from uuid import UUID
class ValidationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected: str = Field(min_length=1,max_length=2000)
    observed: str = Field(min_length=1,max_length=2000)
    evidence: str = Field(min_length=1,max_length=3000)
    verdict: Literal['pass','fail','inconclusive']
    @field_validator("expected", "observed", "evidence")
    @classmethod
    def nonblank(cls, value):
        value=value.strip()
        if not value: raise ValueError("Value must contain non-whitespace evidence")
        return value
class ComparisonInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    original_assessment_id: UUID
    subsequent_assessment_id: UUID

class TrainingRegisterInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: "TargetInput"

class TrainingResetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_generation: int = Field(ge=1)
    confirmation: Literal["RESET VULNARENA TRAINING DATA"]

class ZapScanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint_url: str = Field(min_length=8, max_length=820)

from app.schemas.contracts import TargetInput
TrainingRegisterInput.model_rebuild()
