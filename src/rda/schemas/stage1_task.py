"""Schema for Stage 1 Task Formulation backed by Stage 1 semi-open catalog."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from rda.catalogs.stage1_catalog import (
    STAGE1_CATALOG_VERSION,
    ColumnRole,
    ConstraintTag,
    DeliverableTag,
    InferenceGoal,
    TaskType,
)


class ColumnRoleAssignment(BaseModel):
    """Explicit role assignment for a raw dataset column."""

    model_config = ConfigDict(extra="forbid")

    column: str
    role: ColumnRole
    justification: str | None = None

    @model_validator(mode="after")
    def _validate_other_justification(self) -> ColumnRoleAssignment:
        if self.role == "other" and not (self.justification and self.justification.strip()):
            raise ValueError(
                f"ColumnRoleAssignment for '{self.column}' with role='other' requires a non-empty justification."
            )
        return self


class TaskSpec(BaseModel):
    """Structured formulation of the user's analytical task."""

    model_config = ConfigDict(extra="forbid")

    catalog_version: str = STAGE1_CATALOG_VERSION
    objective: str
    task_type: TaskType
    task_type_justification: str | None = None
    secondary_tasks: list[TaskType] = Field(default_factory=list)
    inference_goal: InferenceGoal | None = None
    inference_goal_justification: str | None = None
    column_roles: list[ColumnRoleAssignment] = Field(default_factory=list)

    # Legacy & auto-derived column lists retained for backward compatibility
    target_column: str | None = None
    feature_columns: list[str] = Field(default_factory=list)
    group_columns: list[str] = Field(default_factory=list)
    id_columns: list[str] = Field(default_factory=list)

    required_deliverables: list[DeliverableTag] = Field(default_factory=list)
    custom_deliverables: list[str] = Field(default_factory=list)
    methodological_constraints: list[ConstraintTag] = Field(default_factory=list)
    custom_constraints: list[str] = Field(default_factory=list)

    initial_hypotheses: list[str] = Field(default_factory=list)
    business_constraints: list[str] = Field(default_factory=list)
    completion_criteria: list[str] = Field(default_factory=list)
    rationale: str | None = None

    @model_validator(mode="after")
    def _validate_and_derive(self) -> TaskSpec:
        if self.task_type == "other" and not (
            self.task_type_justification and self.task_type_justification.strip()
        ):
            raise ValueError(
                "task_type='other' requires a non-empty task_type_justification."
            )

        if self.inference_goal == "other" and not (
            self.inference_goal_justification and self.inference_goal_justification.strip()
        ):
            raise ValueError(
                "inference_goal='other' requires a non-empty inference_goal_justification."
            )

        if "other" in self.required_deliverables and not self.custom_deliverables:
            raise ValueError(
                "'other' in required_deliverables requires non-empty custom_deliverables."
            )

        if "other" in self.methodological_constraints and not self.custom_constraints:
            raise ValueError(
                "'other' in methodological_constraints requires non-empty custom_constraints."
            )

        if (
            not self.required_deliverables
            and not self.custom_deliverables
            and not self.completion_criteria
        ):
            raise ValueError(
                "Provide at least one entry in required_deliverables, custom_deliverables, or completion_criteria."
            )

        if self.column_roles:
            if self.target_column is None:
                primaries = [
                    r.column for r in self.column_roles if r.role == "primary_outcome"
                ]
                if primaries:
                    self.target_column = primaries[0]
            if not self.feature_columns:
                self.feature_columns = [
                    r.column
                    for r in self.column_roles
                    if r.role == "predictor_or_covariate"
                ]
            if not self.group_columns:
                self.group_columns = [
                    r.column
                    for r in self.column_roles
                    if r.role == "treatment_or_group"
                ]
            if not self.id_columns:
                self.id_columns = [
                    r.column for r in self.column_roles if r.role == "identifier"
                ]

        return self
