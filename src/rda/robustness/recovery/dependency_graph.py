"""Explicit 6-stage DependencyGraph (DAG) supporting exact downstream invalidation."""

from __future__ import annotations

from collections import deque

from rda.schemas.trace import StageName

STAGE_ORDER: tuple[StageName, ...] = (
    "stage0_ingest",
    "stage1_task",
    "stage2_profile",
    "stage3_plan",
    "stage4_prep",
    "stage5_execution",
    "stage6_report",
)

# Directed forward dependency edges: parent -> children that consume parent artifacts.
FORWARD_EDGES: dict[StageName, tuple[StageName, ...]] = {
    "stage0_ingest": ("stage1_task", "stage2_profile"),
    "stage1_task": ("stage2_profile", "stage3_plan"),
    "stage2_profile": ("stage3_plan",),
    "stage3_plan": ("stage4_prep",),
    "stage4_prep": ("stage5_execution",),
    "stage5_execution": ("stage6_report",),
    "stage6_report": (),
}


class DependencyGraph:
    """Directed acyclic dependency graph over RDA stages 0..6 for Dependency-Directed Backtracking."""

    @staticmethod
    def downstream_stages(
        stage: StageName, include_self: bool = False
    ) -> list[StageName]:
        """Return all stages transitively dependent on `stage` in canonical topological order."""
        visited: set[StageName] = set()
        queue: deque[StageName] = deque(FORWARD_EDGES.get(stage, ()))
        while queue:
            cur = queue.popleft()
            if cur in visited:
                continue
            visited.add(cur)
            for nxt in FORWARD_EDGES.get(cur, ()):
                if nxt not in visited:
                    queue.append(nxt)
        if include_self:
            visited.add(stage)
        return [s for s in STAGE_ORDER if s in visited]

    @staticmethod
    def upstream_stages(stage: StageName) -> list[StageName]:
        """Return all strict ancestor stages of `stage` in canonical topological order."""
        reverse: dict[StageName, list[StageName]] = {s: [] for s in STAGE_ORDER}
        for parent, children in FORWARD_EDGES.items():
            for child in children:
                reverse[child].append(parent)
        visited: set[StageName] = set()
        queue: deque[StageName] = deque(reverse.get(stage, []))
        while queue:
            cur = queue.popleft()
            if cur in visited:
                continue
            visited.add(cur)
            for prev in reverse.get(cur, []):
                if prev not in visited:
                    queue.append(prev)
        return [s for s in STAGE_ORDER if s in visited]

    @staticmethod
    def invalidation_plan(
        target_stage: StageName,
        invalidate_self: bool = False,
    ) -> tuple[list[StageName], list[StageName]]:
        """Return (invalidate_stages, preserved_stages) when backtracking to `target_stage`."""
        to_invalidate = set(
            DependencyGraph.downstream_stages(target_stage, include_self=invalidate_self)
        )
        invalidate_list = [s for s in STAGE_ORDER if s in to_invalidate]
        preserved_list = [s for s in STAGE_ORDER if s not in to_invalidate]
        return invalidate_list, preserved_list
