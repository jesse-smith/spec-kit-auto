"""T017: Parse tasks.md for implementation phases and tasks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class ParsedTask:
    """A single task extracted from tasks.md."""

    id: str | None
    description: str
    completed: bool
    parallel: bool


@dataclass
class ParsedPhase:
    """A phase heading with its tasks."""

    name: str
    number: int | None
    tasks: list[ParsedTask] = field(default_factory=list)


_PHASE_HEADING_RE = re.compile(r"^##\s+(.+)$")
_PHASE_NUMBER_RE = re.compile(r"Phase\s+(\d+)")
_TASK_RE = re.compile(r"^-\s+\[([ xX])\]\s+(.*)")
_TASK_ID_RE = re.compile(r"(?:\[)?(T\d+)(?:\])?")
_PARALLEL_RE = re.compile(r"\[P\]")


def parse_tasks_file(content: str) -> list[ParsedPhase]:
    """Parse tasks.md content into structured phases and tasks.

    Extracts phase headings (## Phase N: Title) and checklist items (- [ ] ...).
    """
    phases: list[ParsedPhase] = []
    current_phase: ParsedPhase | None = None

    for line in content.splitlines():
        # Check for phase heading
        heading_match = _PHASE_HEADING_RE.match(line)
        if heading_match:
            name = heading_match.group(1).strip()
            number_match = _PHASE_NUMBER_RE.search(name)
            number = int(number_match.group(1)) if number_match else None
            current_phase = ParsedPhase(name=name, number=number)
            phases.append(current_phase)
            continue

        # Check for task item
        task_match = _TASK_RE.match(line)
        if task_match and current_phase is not None:
            check = task_match.group(1)
            text = task_match.group(2)

            id_match = _TASK_ID_RE.search(text)
            task_id = id_match.group(1) if id_match else None

            current_phase.tasks.append(ParsedTask(
                id=task_id,
                description=text,
                completed=check.lower() == "x",
                parallel=bool(_PARALLEL_RE.search(text)),
            ))

    return phases
