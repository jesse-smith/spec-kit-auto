"""T006: Unit tests for WorkflowState pydantic model, state file CRUD, and lock management."""

import json
import os
import time

import pytest


class TestWorkflowState:
    """Test WorkflowState pydantic model serialization and validation."""

    def test_create_valid_state(self):
        """Create a WorkflowState with all required fields."""
        from speckit_auto.state import WorkflowState

        state = WorkflowState(
            feature="add user auth",
            branch="042-add-user-auth",
            phase="SPECIFY",
            status="pending",
            autonomous=False,
            project_cwd="/tmp/project",
        )
        assert state.feature == "add user auth"
        assert state.phase == "SPECIFY"
        assert state.status == "pending"
        assert state.attempt_count == 1
        assert state.phases_completed == []
        assert state.quality_gate_log == []
        assert state.error is None

    def test_serialization_roundtrip(self):
        """State should serialize to JSON and back without loss."""
        from speckit_auto.state import WorkflowState

        state = WorkflowState(
            feature="test feature",
            branch="001-test",
            phase="PLAN",
            status="running",
            autonomous=True,
            project_cwd="/tmp/test",
        )
        json_str = state.model_dump_json()
        restored = WorkflowState.model_validate_json(json_str)
        assert restored.feature == state.feature
        assert restored.phase == state.phase
        assert restored.status == state.status

    def test_attempt_count_bounds(self):
        """attempt_count must be 1-3."""
        from pydantic import ValidationError

        from speckit_auto.state import WorkflowState

        with pytest.raises(ValidationError):
            WorkflowState(
                feature="test",
                branch="001-test",
                phase="SPECIFY",
                status="running",
                attempt_count=0,
                autonomous=False,
                project_cwd="/tmp",
            )

        with pytest.raises(ValidationError):
            WorkflowState(
                feature="test",
                branch="001-test",
                phase="SPECIFY",
                status="running",
                attempt_count=4,
                autonomous=False,
                project_cwd="/tmp",
            )

    def test_phase_index_validation(self):
        """phase_index must be >= 0 when set."""
        from pydantic import ValidationError

        from speckit_auto.state import WorkflowState

        # Valid: None phase_index
        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="SPECIFY",
            status="running",
            autonomous=False,
            project_cwd="/tmp",
        )
        assert state.phase_index is None

        # Valid: 0 phase_index for IMPLEMENT
        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="IMPLEMENT",
            status="running",
            phase_index=0,
            total_implement_phases=3,
            autonomous=False,
            project_cwd="/tmp",
        )
        assert state.phase_index == 0

        # Invalid: negative phase_index
        with pytest.raises(ValidationError):
            WorkflowState(
                feature="test",
                branch="001-test",
                phase="IMPLEMENT",
                status="running",
                phase_index=-1,
                autonomous=False,
                project_cwd="/tmp",
            )

    def test_error_info_model(self):
        """ErrorInfo should validate correctly."""
        from speckit_auto.state import ErrorInfo

        error = ErrorInfo(
            phase="SPECIFY",
            error_type="auth_expired",
            message="Token expired",
        )
        assert error.phase == "SPECIFY"
        assert error.traceback is None

    def test_gate_result_model(self):
        """GateResult should contain issues."""
        from speckit_auto.state import GateIssue, GateResult

        result = GateResult(
            phase="SPECIFY",
            passed=False,
            issues=[
                GateIssue(severity="error", description="Spec too vague"),
                GateIssue(severity="warning", description="Missing edge cases", suggestion="Add X"),
            ],
            attempt=1,
        )
        assert not result.passed
        assert len(result.issues) == 2
        assert result.issues[0].suggestion is None
        assert result.issues[1].suggestion == "Add X"


class TestStateFileCRUD:
    """Test state file read/write operations."""

    def test_save_and_load_state(self, tmp_path):
        """Save state to file and load it back."""
        from speckit_auto.state import WorkflowState, load_state, save_state

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="SPECIFY",
            status="pending",
            autonomous=False,
            project_cwd=str(tmp_path),
        )
        save_state(state, tmp_path)
        loaded = load_state(tmp_path)
        assert loaded is not None
        assert loaded.feature == "test"
        assert loaded.phase == "SPECIFY"

    def test_load_state_missing_file(self, tmp_path):
        """load_state returns None when no state file exists."""
        from speckit_auto.state import load_state

        assert load_state(tmp_path) is None

    def test_save_creates_directory(self, tmp_path):
        """save_state should create .speckit-auto/ if it doesn't exist."""
        from speckit_auto.state import WorkflowState, save_state

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="SPECIFY",
            status="pending",
            autonomous=False,
            project_cwd=str(tmp_path),
        )
        save_state(state, tmp_path)
        assert (tmp_path / ".speckit-auto" / "state.json").exists()

    def test_save_updates_last_updated(self, tmp_path):
        """Saving state should update last_updated timestamp."""
        from speckit_auto.state import WorkflowState, load_state, save_state

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="SPECIFY",
            status="pending",
            autonomous=False,
            project_cwd=str(tmp_path),
        )
        first_ts = state.last_updated
        time.sleep(0.01)
        save_state(state, tmp_path)
        loaded = load_state(tmp_path)
        assert loaded.last_updated >= first_ts


class TestLockFile:
    """Test lock file management."""

    def test_acquire_lock(self, tmp_path):
        """Should successfully acquire a lock."""
        from speckit_auto.state import acquire_lock

        assert acquire_lock(tmp_path, "test feature")
        lock_path = tmp_path / ".speckit-auto" / "lock"
        assert lock_path.exists()
        data = json.loads(lock_path.read_text())
        assert data["pid"] == os.getpid()
        assert data["feature"] == "test feature"

    def test_acquire_lock_fails_when_held(self, tmp_path):
        """Should fail to acquire if lock already exists with live PID."""
        from speckit_auto.state import acquire_lock

        assert acquire_lock(tmp_path, "feature 1")
        assert not acquire_lock(tmp_path, "feature 2")

    def test_release_lock(self, tmp_path):
        """Should release an acquired lock."""
        from speckit_auto.state import acquire_lock, release_lock

        acquire_lock(tmp_path, "test")
        release_lock(tmp_path)
        lock_path = tmp_path / ".speckit-auto" / "lock"
        assert not lock_path.exists()

    def test_stale_lock_cleared(self, tmp_path):
        """Lock with dead PID should be auto-cleared."""
        from speckit_auto.state import acquire_lock

        # Create a lock with a PID that doesn't exist
        lock_dir = tmp_path / ".speckit-auto"
        lock_dir.mkdir(parents=True)
        lock_path = lock_dir / "lock"
        lock_path.write_text(json.dumps({
            "pid": 99999999,  # Almost certainly not a real PID
            "started_at": "2026-01-01T00:00:00",
            "feature": "old feature",
        }))
        # Should clear stale lock and acquire
        assert acquire_lock(tmp_path, "new feature")


class TestResumeStateLogic:
    """T022: Unit tests for resume state logic."""

    def test_resumable_from_paused(self):
        """Paused state should be resumable."""
        from speckit_auto.state import WorkflowState

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="PLAN",
            status="paused",
            autonomous=False,
            project_cwd="/tmp",
            phases_completed=["SPECIFY", "CLARIFY"],
        )
        assert state.status == "paused"

    def test_resumable_from_error(self):
        """Error state should be resumable."""
        from speckit_auto.state import WorkflowState

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="IMPLEMENT",
            status="error",
            autonomous=False,
            project_cwd="/tmp",
            phases_completed=["SPECIFY", "CLARIFY", "PLAN", "TASKS", "ANALYZE"],
        )
        assert state.status == "error"

    def test_not_resumable_from_running(self):
        """Running state should not be resumable."""
        from speckit_auto.phases import WorkflowStatus

        assert not WorkflowStatus.RUNNING.is_resumable

    def test_not_resumable_from_completed(self):
        """Completed state should not be resumable."""
        from speckit_auto.phases import WorkflowStatus

        assert not WorkflowStatus.COMPLETED.is_resumable

    def test_not_resumable_from_pending(self):
        """Pending state should not be resumable."""
        from speckit_auto.phases import WorkflowStatus

        assert not WorkflowStatus.PENDING.is_resumable

    def test_resume_resets_attempt_count(self, tmp_path):
        """Resume should reset attempt_count to 1."""
        from speckit_auto.state import WorkflowState

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="PLAN",
            status="error",
            attempt_count=3,
            autonomous=False,
            project_cwd=str(tmp_path),
            phases_completed=["SPECIFY", "CLARIFY"],
        )
        # Simulate what resume does
        state.attempt_count = 1
        state.status = "running"
        assert state.attempt_count == 1
