from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class AnalysisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(max_length=2000)
    technical_explanation: str = Field(max_length=5000)
    root_cause: str = Field(max_length=3000)
    security_impact: str = Field(max_length=3000)
    risk_assessment: str = Field(max_length=3000)
    suggested_remediation: list[str] = Field(max_length=12)
    secure_code_example: str | None = Field(max_length=5000)
    validation_recommendations: list[str] = Field(max_length=12)
    confidence_level: Literal["low", "medium", "high"]
    missing_evidence: list[str] = Field(max_length=12)
    evidence_assessment: str = Field(max_length=2000)
    cvss_interpretation: str = Field(max_length=2000)
    false_positive_considerations: list[str] = Field(max_length=10)
    technical_report: str = Field(max_length=5000)
    comparison: str | None = Field(max_length=3000)

class ChatInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=3000)
    vulnerability_id: str | None = None
