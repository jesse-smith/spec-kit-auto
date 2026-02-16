"""T009: Pydantic models for workflow state, gate results, errors, and lock management."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

STATE_DIR = ".speckit-auto"
STATE_FILE = "state.json"
LOCK_FILE = "lock"


class GateIssue(BaseModel):
    """A single issue found by a quality gate."""

    severity: str  # "error" or "warning"
    description: str
    suggestion: str | None = None


class GateResult(BaseModel):
    """Quality gate evaluation result."""

    phase: str
    passed: bool
    issues: list[GateIssue] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    attempt: int = 1


class ErrorInfo(BaseModel):
    """Error details when workflow is in error state."""

    phase: str
    error_type: str
    message: str
    traceback: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class WorkflowState(BaseModel):
    """Central persistence entity for the workflow."""

    feature: str
    branch: str
    phase: str
    status: str = "pending"
    phase_index: int | None = Field(default=None, ge=0)
    total_implement_phases: int | None = Field(default=None, ge=1)
    attempt_count: int = Field(default=1, ge=1, le=3)
    autonomous: bool = False
    group_session_id: str | None = None
    quality_gate_log: list[GateResult] = Field(default_factory=list)
    error: ErrorInfo | None = None
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    last_updated: datetime = Field(default_factory=lambda: datetime.now(UTC))
    project_cwd: str
    phases_completed: list[str] = Field(default_factory=list)


def _state_dir(project_dir: Path) -> Path:
    return project_dir / STATE_DIR


def _state_path(project_dir: Path) -> Path:
    return _state_dir(project_dir) / STATE_FILE


def _lock_path(project_dir: Path) -> Path:
    return _state_dir(project_dir) / LOCK_FILE


def save_state(state: WorkflowState, project_dir: Path) -> None:
    """Save workflow state to .speckit-auto/state.json."""
    state.last_updated = datetime.now(UTC)
    d = _state_dir(project_dir)
    d.mkdir(parents=True, exist_ok=True)
    _state_path(project_dir).write_text(state.model_dump_json(indent=2))


def load_state(project_dir: Path) -> WorkflowState | None:
    """Load workflow state from .speckit-auto/state.json. Returns None if missing."""
    path = _state_path(project_dir)
    if not path.exists():
        return None
    return WorkflowState.model_validate_json(path.read_text())


def _is_pid_alive(pid: int) -> bool:
    """Check if a process with the given PID is still running."""
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


def acquire_lock(project_dir: Path, feature: str) -> bool:
    """Acquire the workflow lock. Returns True on success, False if already held."""
    d = _state_dir(project_dir)
    d.mkdir(parents=True, exist_ok=True)
    lock = _lock_path(project_dir)

    # Check for existing lock
    if lock.exists():
        try:
            data = json.loads(lock.read_text())
            if _is_pid_alive(data.get("pid", 0)):
                return False  # Lock is held by a live process
            # Stale lock — clear it
            lock.unlink()
        except (json.JSONDecodeError, KeyError):
            lock.unlink()  # Corrupted lock file

    # Acquire lock atomically
    try:
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        lock_data = json.dumps({
            "pid": os.getpid(),
            "started_at": datetime.now(UTC).isoformat(),
            "feature": feature,
        })
        os.write(fd, lock_data.encode())
        os.close(fd)
        return True
    except FileExistsError:
        return False  # Race condition — another process got the lock


def release_lock(project_dir: Path) -> None:
    """Release the workflow lock."""
    lock = _lock_path(project_dir)
    if lock.exists():
        lock.unlink()
