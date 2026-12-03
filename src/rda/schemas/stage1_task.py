"""Schema for Stage 1 Task Formulation."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TaskType = Literal[
    "eda",
    "hypothesis_testing",
    "clustering",
    "classification",
    "regression",
    "mixed",
]


class TaskSpec(BaseModel):
    """Structured formulation of the user's analytical task."""

    model_config = ConfigDict(extra="forbid")

    objective: str
    task_type: TaskType
    target_column: str | None = None
    feature_columns: list[str] = Field(default_factory=list)
    group_columns: list[str] = Field(default_factory=list)
    id_columns: list[str] = Field(default_factory=list)
    initial_hypotheses: list[str] = Field(default_factory=list)
    business_constraints: list[str] = Field(default_factory=list)
    completion_criteria: list[str] = Field(min_length=1)
