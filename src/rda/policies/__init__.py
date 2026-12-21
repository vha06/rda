"""Policy registry for Reliable Data-Agent."""

from rda.policies.base import BasePolicy, PolicyResult
from rda.policies.robustness import RobustnessPolicy
from rda.policies.vanilla import VanillaPolicy

POLICY_REGISTRY: dict[str, type[BasePolicy]] = {
    "vanilla": VanillaPolicy,
    "robustness": RobustnessPolicy,
}


def get_policy(name: str) -> BasePolicy:
    """Instantiate a registered policy by name."""
    cls = POLICY_REGISTRY.get(name)
    if cls is None:
        available = ", ".join(sorted(POLICY_REGISTRY.keys()))
        raise ValueError(f"Unknown policy '{name}'. Available policies: {available}")
    return cls()


__all__ = [
    "BasePolicy",
    "POLICY_REGISTRY",
    "PolicyResult",
    "RobustnessPolicy",
    "VanillaPolicy",
    "get_policy",
]
