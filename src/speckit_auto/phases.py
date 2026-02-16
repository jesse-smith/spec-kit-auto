"""T008: Phase definitions, prompts, and phase groups for the speckit workflow."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class PhaseID(StrEnum):
    """Ordered phases in the workflow pipeline."""

    SPECIFY = "SPECIFY"
    CLARIFY = "CLARIFY"
    PLAN = "PLAN"
    TASKS = "TASKS"
    ANALYZE = "ANALYZE"
    IMPLEMENT = "IMPLEMENT"
    PR = "PR"
    CI = "CI"
    COMPLETE = "COMPLETE"

    def next(self) -> PhaseID | None:
        """Return the next phase in order, or None if this is COMPLETE."""
        members = list(PhaseID)
        idx = members.index(self)
        if idx + 1 < len(members):
            return members[idx + 1]
        return None


class WorkflowStatus(StrEnum):
    """Workflow status values."""

    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"
    COMPLETED = "completed"
    SKIPPED = "skipped"

    @property
    def is_resumable(self) -> bool:
        return self in (WorkflowStatus.PAUSED, WorkflowStatus.ERROR)

    @property
    def is_skippable(self) -> bool:
        return self in (WorkflowStatus.PAUSED, WorkflowStatus.ERROR)


@dataclass(frozen=True)
class PhaseDefinition:
    """Configuration for a single workflow phase."""

    id: PhaseID
    group: int
    prompt_template: str
    has_quality_gate: bool = False
    commits_artifacts: bool = True
    tools: list[str] | None = None


PHASE_DEFINITIONS: dict[PhaseID, PhaseDefinition] = {
    PhaseID.SPECIFY: PhaseDefinition(
        id=PhaseID.SPECIFY,
        group=1,
        prompt_template="/speckit.specify '{feature}'",
        has_quality_gate=True,
        commits_artifacts=True,
    ),
    PhaseID.CLARIFY: PhaseDefinition(
        id=PhaseID.CLARIFY,
        group=2,
        prompt_template="/speckit.clarify",
        has_quality_gate=False,
        commits_artifacts=True,
    ),
    PhaseID.PLAN: PhaseDefinition(
        id=PhaseID.PLAN,
        group=3,
        prompt_template="/speckit.plan",
        has_quality_gate=True,
        commits_artifacts=True,
    ),
    PhaseID.TASKS: PhaseDefinition(
        id=PhaseID.TASKS,
        group=3,
        prompt_template="/speckit.tasks",
        has_quality_gate=True,
        commits_artifacts=True,
    ),
    PhaseID.ANALYZE: PhaseDefinition(
        id=PhaseID.ANALYZE,
        group=4,
        prompt_template="/speckit.analyze",
        has_quality_gate=False,
        commits_artifacts=True,
    ),
    PhaseID.IMPLEMENT: PhaseDefinition(
        id=PhaseID.IMPLEMENT,
        group=5,
        prompt_template="/speckit.implement",
        has_quality_gate=False,
        commits_artifacts=True,
    ),
    PhaseID.PR: PhaseDefinition(
        id=PhaseID.PR,
        group=6,
        prompt_template="Push the current branch and create a pull request for this feature.",
        has_quality_gate=False,
        commits_artifacts=False,
    ),
    PhaseID.CI: PhaseDefinition(
        id=PhaseID.CI,
        group=6,
        prompt_template=(
            "Check CI status for the pull request. "
            "If any checks failed, fix the issues and push again."
        ),
        has_quality_gate=False,
        commits_artifacts=True,
    ),
    PhaseID.COMPLETE: PhaseDefinition(
        id=PhaseID.COMPLETE,
        group=7,
        prompt_template="/speckit.complete",
        has_quality_gate=False,
        commits_artifacts=False,
    ),
}
