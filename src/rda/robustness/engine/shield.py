"""RiskTierClassifier & ActionSpaceShield: builds AdmissibilityContract from Layer-1 sensors."""

from __future__ import annotations

from rda.robustness.engine.invariants import DeclarativeInvariantCatalog, StageContext
from rda.robustness.recovery.schemas import (
    AdmissibilityContract,
    InvariantRuleSpec,
    InvariantViolation,
    RiskProfile,
    RiskTier,
)
from rda.robustness.sensors.data_sensor import DataViabilityReport, RiskVector
from rda.robustness.sensors.env_sensor import EnvCapabilityManifest
from rda.schemas.trace import StageName


class RiskTierClassifier:
    """Maps a DataViabilityReport (+ EnvCapabilityManifest) into 3 adaptive operational tiers."""

    @staticmethod
    def classify(
        viability: DataViabilityReport,
        env_manifest: EnvCapabilityManifest | None = None,
        axis_threshold: float = 0.35,
    ) -> RiskProfile:
        elevated = viability.risk_vector.elevated_axes(threshold=axis_threshold)
        if viability.is_hard_breakdown:
            tier: RiskTier = "BEYOND_BREAKDOWN"
        elif elevated:
            tier = "DEGRADED_ADAPTIVE"
        else:
            tier = "CLEAN"

        return RiskProfile(
            tier=tier,
            elevated_axes=elevated,
            hard_breakdown_codes=sorted(viability.breakdown_codes()),
            signal_codes=sorted(viability.signal_codes()),
            risk_vector=viability.risk_vector,
            unavailable_packages=(
                list(env_manifest.unavailable_packages) if env_manifest is not None else []
            ),
        )

    @staticmethod
    def default_clean_profile(
        env_manifest: EnvCapabilityManifest | None = None,
    ) -> RiskProfile:
        return RiskProfile(
            tier="CLEAN",
            elevated_axes=[],
            hard_breakdown_codes=[],
            signal_codes=[],
            risk_vector=RiskVector(r_clean=0.0, r_dist=0.0, r_struct=0.0, r_env=0.0),
            unavailable_packages=(
                list(env_manifest.unavailable_packages) if env_manifest is not None else []
            ),
        )


class ActionSpaceShield:
    """Evaluates active declarative invariants for a stage and returns an AdmissibilityContract."""

    @staticmethod
    def evaluate_stage(
        stage: StageName,
        ctx: StageContext,
    ) -> AdmissibilityContract:
        risk_profile = ctx.risk_profile or RiskTierClassifier.default_clean_profile(
            ctx.env_manifest
        )
        stage_invariants = DeclarativeInvariantCatalog.for_stage(stage)

        active_specs: list[InvariantRuleSpec] = []
        pruned_actions: list[str] = []
        required_props: list[str] = []
        admissible_dirs: list[str] = []
        violations: list[InvariantViolation] = []

        for inv in stage_invariants:
            if not inv.is_active(ctx):
                continue
            active_specs.append(inv.spec)
            required_props.append(inv.spec.required_property)
            pruned_actions.extend(inv.spec.pruned_actions)
            admissible_dirs.extend(inv.spec.admissible_alternatives)

            violation = inv.check(ctx)
            if violation is not None:
                violations.append(violation)
                pruned_actions.extend(violation.pruned_actions)
                admissible_dirs.extend(violation.admissible_alternatives)

        has_hard = any(v.severity == "hard" for v in violations)
        return AdmissibilityContract(
            stage=stage,
            risk_tier=risk_profile.tier,
            elevated_axes=list(risk_profile.elevated_axes),
            active_rules=active_specs,
            pruned_actions=list(dict.fromkeys(pruned_actions)),
            required_properties=list(dict.fromkeys(required_props)),
            admissible_directions=list(dict.fromkeys(admissible_dirs)),
            violations=violations,
            admissible=not has_hard,
        )
