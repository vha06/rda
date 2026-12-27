"""Schemas for Stage 6 Insight Synthesis and Final Report backed by Stage 6 semi-open catalog."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from rda.catalogs.stage6_catalog import (
    STAGE6_CATALOG_VERSION,
    ClaimType,
    ConfidenceLevel,
    EffectDirection,
    OverallVerdict,
    SupportLevel,
)


class AnalyticalClaim(BaseModel):
    """Structured analytical claim linked to quantitative evidence keys."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    statement: str
    claim_type: ClaimType | None = None
    support_level: SupportLevel | None = None
    effect_direction: EffectDirection | None = None
    confidence_level: ConfidenceLevel | None = None
    evidence_keys: list[str] = Field(default_factory=list)
    cited_values: dict[str, Any] = Field(default_factory=dict)
    confidence_note: str | None = None
    justification: str | None = None

    @model_validator(mode="after")
    def _validate_other_justification(self) -> AnalyticalClaim:
        if (
            self.claim_type == "other" or self.support_level == "other"
        ) and not (self.justification and self.justification.strip()):
            raise ValueError(
                f"AnalyticalClaim '{self.claim_id}' using 'other' for claim_type or support_level requires a non-empty justification."
            )
        return self


class ExternalHypothesis(BaseModel):
    """Domain or causal hypothesis NOT verified by the dataset (separated from observed claims)."""

    model_config = ConfigDict(extra="forbid")

    hypothesis_id: str
    statement: str
    basis: str = "external_domain_knowledge_unverified_by_table"
    linked_claim_ids: list[str] = Field(default_factory=list)


class FinalReport(BaseModel):
    """Stage 6 structured report artifact with automated evidence audit."""

    model_config = ConfigDict(extra="forbid")

    catalog_version: str = STAGE6_CATALOG_VERSION
    title: str
    overall_verdict: OverallVerdict | None = None
    overall_verdict_justification: str | None = None
    executive_summary: str
    methodology_summary: str
    claims: list[AnalyticalClaim] = Field(min_length=1)
    external_hypotheses: list[ExternalHypothesis] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    evidence_audit: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_other_verdict(self) -> FinalReport:
        if self.overall_verdict == "other" and not (
            self.overall_verdict_justification
            and self.overall_verdict_justification.strip()
        ):
            raise ValueError(
                "FinalReport with overall_verdict='other' requires a non-empty overall_verdict_justification."
            )
        return self
