"""Policy registry for Reliable Data-Agent."""

from rda.policies.adaptive_robust import AdaptiveRobustPolicy
from rda.policies.base import BasePolicy, PolicyResult
from rda.policies.vanilla import VanillaPolicy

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


__all__ = [
    "AdaptiveRobustPolicy",
    "BasePolicy",
    "POLICY_REGISTRY",
    "PolicyResult",
    "VanillaPolicy",
    "get_policy",
]
