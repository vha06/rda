"""Policy registry and run-context loader for Reliable Data-Agent."""

from __future__ import annotations

from typing import TYPE_CHECKING

from rda.policies.adaptive_robust import AdaptiveRobustPolicy
from rda.policies.base import BasePolicy, PolicyResult
from rda.policies.vanilla import VanillaPolicy

if TYPE_CHECKING:
    from rda.core.state import RunManager

POLICY_REGISTRY: dict[str, type[BasePolicy]] = {
    "vanilla": VanillaPolicy,
    "adaptive_robust": AdaptiveRobustPolicy,
}


def get_policy(name: str) -> BasePolicy:
    """Instantiate a registered policy by name."""
    cls = POLICY_REGISTRY.get(name)
    if cls is None:
        available = ", ".join(sorted(POLICY_REGISTRY.keys()))
        raise ValueError(f"Unknown policy '{name}'. Available policies: {available}")
    return cls()


def load_policy_for_run(run_mgr: RunManager) -> BasePolicy:
    """Instantiate a run's policy hydrated with live Layer-1/3 artifacts when using adaptive_robust."""
    name = run_mgr.manifest.policy
    if name != "adaptive_robust":
        return get_policy(name)

    from rda.robustness.recovery.backtracker import NegativeConstraintMemory
    from rda.robustness.recovery.schemas import RiskProfile
    from rda.robustness.sensors.env_sensor import EnvCapabilityManifest

    env_manifest: EnvCapabilityManifest | None = None
    if run_mgr.artifact_exists("00_env_capabilities.json"):
        env_manifest = EnvCapabilityManifest.model_validate(
            run_mgr.load_json("00_env_capabilities.json")
        )

    risk_profile: RiskProfile | None = None
    if run_mgr.artifact_exists("02_viability_risk.json"):
        risk_profile = RiskProfile.model_validate(
            run_mgr.load_json("02_viability_risk.json")
        )

    pruned_sigs: set[str] = set()
    mem_path = run_mgr.run_dir / "negative_constraints.json"
    if mem_path.exists():
        mem = NegativeConstraintMemory.load(mem_path)
        pruned_sigs = mem.pruned_signatures_for("stage3_plan")

    return AdaptiveRobustPolicy(
        risk_profile=risk_profile,
        env_manifest=env_manifest,
        pruned_signatures=pruned_sigs,
    )


__all__ = [
    "AdaptiveRobustPolicy",
    "BasePolicy",
    "POLICY_REGISTRY",
    "PolicyResult",
    "VanillaPolicy",
    "get_policy",
    "load_policy_for_run",
]
