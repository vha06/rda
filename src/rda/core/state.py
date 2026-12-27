"""Run directory state management, hashing, JSON serialization, and trace logging."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import shutil
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel

from rda.schemas import RunManifest, StageName, TraceEvent

DEFAULT_RUNS_DIR = Path("runs")


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_bytes(data: bytes) -> str:
    """Compute SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def to_json_safe(obj: Any) -> Any:
    """Recursively convert pandas/numpy/NaN values into strict JSON-safe primitives."""
    if obj is None:
        return None
    if isinstance(obj, BaseModel):
        return to_json_safe(obj.model_dump())
    if isinstance(obj, dict):
        return {str(k): to_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_json_safe(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        if math.isnan(val) or math.isinf(val):
            return None
        return val
    if isinstance(obj, (pd.Timestamp, dt.datetime, dt.date)):
        return obj.isoformat()
    if obj is pd.NA or obj is pd.NaT:
        return None
    try:
        if pd.isna(obj):
            return None
    except (TypeError, ValueError):
        pass
    return obj


class RunManager:
    """Manages filesystem state, artifacts, and immutable trace log for a run."""

    def __init__(self, run_dir: Path, manifest: RunManifest) -> None:
        self.run_dir = run_dir.resolve()
        self.manifest = manifest

    @property
    def raw_data_dir(self) -> Path:
        return self.run_dir / "raw_data"

    @property
    def raw_dataset_path(self) -> Path:
        return self.raw_data_dir / self.manifest.raw_dataset_filename

    @property
    def workspace_dir(self) -> Path:
        return self.run_dir / "workspace"

    @property
    def prepared_dir(self) -> Path:
        return self.workspace_dir / "prepared_data"

    @property
    def artifacts_dir(self) -> Path:
        return self.workspace_dir / "artifacts"

    @property
    def metrics_ledger_path(self) -> Path:
        return self.workspace_dir / "metrics_ledger.json"

    @property
    def trace_path(self) -> Path:
        return self.run_dir / "trace.jsonl"

    @property
    def manifest_path(self) -> Path:
        return self.run_dir / "manifest.json"

    @classmethod
    def create(
        cls,
        run_id: str,
        dataset_path: Path,
        query: str,
        policy: str = "vanilla",
        execution_mode: Literal["interactive", "autonomous"] = "interactive",
        max_replans: int = 2,
        runs_dir: Path = DEFAULT_RUNS_DIR,
    ) -> RunManager:
        """Initialize a new isolated run directory and copy raw input dataset."""
        if not dataset_path.exists() or not dataset_path.is_file():
            raise FileNotFoundError(f"Dataset file not found: {dataset_path}")

        run_dir = (runs_dir / run_id).resolve()
        if run_dir.exists():
            raise FileExistsError(f"Run directory already exists: {run_dir}")

        raw_dir = run_dir / "raw_data"
        ws_dir = run_dir / "workspace"
        prep_dir = ws_dir / "prepared_data"
        art_dir = ws_dir / "artifacts"
        for d in (run_dir, raw_dir, ws_dir, prep_dir, art_dir):
            d.mkdir(parents=True, exist_ok=True)

        dest_dataset = raw_dir / dataset_path.name
        shutil.copy2(dataset_path, dest_dataset)
        dataset_hash = sha256_file(dest_dataset)
        now = utc_now_iso()

        manifest = RunManifest(
            run_id=run_id,
            created_at=now,
            updated_at=now,
            query=query,
            policy=policy,
            execution_mode=execution_mode,
            raw_dataset_filename=dataset_path.name,
            raw_dataset_sha256=dataset_hash,
            current_stage="stage0_ingest",
            completed_stages=["stage0_ingest"],
            max_replans=max_replans,
        )
        mgr = cls(run_dir=run_dir, manifest=manifest)
        mgr.save_manifest()
        return mgr

    @classmethod
    def load(cls, run_id: str, runs_dir: Path = DEFAULT_RUNS_DIR) -> RunManager:
        """Load an existing run directory by run_id."""
        run_dir = (runs_dir / run_id).resolve()
        manifest_file = run_dir / "manifest.json"
        if not manifest_file.exists():
            raise FileNotFoundError(
                f"Run '{run_id}' not found at {manifest_file}"
            )
        data = json.loads(manifest_file.read_text(encoding="utf-8"))
        manifest = RunManifest.model_validate(data)
        return cls(run_dir=run_dir, manifest=manifest)

    def save_manifest(self) -> None:
        self.manifest.updated_at = utc_now_iso()
        payload = json.dumps(
            to_json_safe(self.manifest.model_dump()), indent=2, ensure_ascii=False
        )
        self.manifest_path.write_text(payload + "\n", encoding="utf-8")

    def save_json(self, filename: str, data: BaseModel | dict[str, Any]) -> tuple[Path, str]:
        """Persist a Pydantic model or dict inside the run directory and return (path, sha256)."""
        target = self.run_dir / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        raw_dict = data.model_dump() if isinstance(data, BaseModel) else data
        serialized = json.dumps(to_json_safe(raw_dict), indent=2, ensure_ascii=False)
        target.write_text(serialized + "\n", encoding="utf-8")
        return target, sha256_file(target)

    def load_json(self, filename: str) -> dict[str, Any]:
        """Load a JSON artifact from the run directory."""
        target = self.run_dir / filename
        if not target.exists():
            raise FileNotFoundError(f"Artifact not found: {target}")
        return json.loads(target.read_text(encoding="utf-8"))

    def artifact_exists(self, filename: str) -> bool:
        return (self.run_dir / filename).exists()

    def append_trace(self, event: TraceEvent) -> None:
        """Append a single immutable trace event line to trace.jsonl."""
        line = json.dumps(to_json_safe(event.model_dump()), ensure_ascii=False)
        with self.trace_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def mark_stage_completed(self, stage: StageName) -> None:
        if stage not in self.manifest.completed_stages:
            self.manifest.completed_stages.append(stage)
        self.manifest.current_stage = stage
        self.save_manifest()

    def invalidate_from_stage(
        self,
        target_stage: StageName,
        invalidate_self: bool = False,
    ) -> list[StageName]:
        """Invalidate downstream stages using DependencyGraph when backtracking to target_stage."""
        from rda.robustness.recovery.dependency_graph import DependencyGraph

        to_invalidate = DependencyGraph.downstream_stages(
            target_stage, include_self=invalidate_self
        )
        for stage in to_invalidate:
            if stage in self.manifest.completed_stages:
                self.manifest.completed_stages.remove(stage)
        self.manifest.current_stage = target_stage
        if self.manifest.status == "completed":
            self.manifest.status = "in_progress"
        self.save_manifest()
        return to_invalidate

    def invalidate_downstream_from_replan(self) -> None:
        """Reset Stage 4-6 completion markers when moving back to Stage 3 via replan."""
        self.invalidate_from_stage("stage3_plan", invalidate_self=False)

    def latest_plan_filename(self) -> str | None:
        if self.manifest.plan_version <= 0:
            return None
        return f"03_plan_v{self.manifest.plan_version}.json"
