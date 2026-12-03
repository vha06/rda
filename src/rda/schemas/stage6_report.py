"""Schemas for Stage 6 Insight Synthesis and Final Report."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AnalyticalClaim(BaseModel):
    """Structured analytical claim linked to quantitative evidence keys."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    statement: str
    evidence_keys: list[str] = Field(default_factory=list)
    cited_values: dict[str, Any] = Field(default_factory=dict)
    confidence_note: str | None = None


class FinalReport(BaseModel):
    """Stage 6 structured report artifact with automated evidence audit."""

    model_config = ConfigDict(extra="forbid")

    title: str
    executive_summary: str
    methodology_summary: str
    claims: list[AnalyticalClaim] = Field(min_length=1)
    limitations: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    evidence_audit: dict[str, Any] = Field(default_factory=dict)
