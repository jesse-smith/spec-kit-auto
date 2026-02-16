"""T015: Integration tests for orchestrator workflow."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from speckit_auto.orchestrator import Orchestrator
from speckit_auto.phases import PhaseID
from speckit_auto.state import WorkflowState, save_state


def _make_state(project_dir: Path, **overrides) -> WorkflowState:
    defaults = {
        "feature": "test feature",
        "branch": "001-test-feature",
        "phase": "SPECIFY",
        "status": "pending",
        "autonomous": False,
        "project_cwd": str(project_dir),
    }
    defaults.update(overrides)
    return WorkflowState(**defaults)


def _mock_session_manager():
    """Create a mock SDKSessionManager that returns success for all queries."""
    manager = AsyncMock()
    result_msg = MagicMock()
    result_msg.is_error = False
    manager.query = AsyncMock(return_value=[result_msg])
    manager.create_session = AsyncMock(return_value=AsyncMock())
    manager.close_session = AsyncMock()
    return manager


class TestOrchestratorWorkflow:
    """Test full phase sequence with mocked SDK."""

    @pytest.mark.asyncio
    async def test_full_workflow_sequence(self, project_dir):
        """Workflow should execute all phases in order."""
        state = _make_state(project_dir)
        save_state(state, project_dir)

        mock_manager = _mock_session_manager()

        with (
            patch("speckit_auto.orchestrator.SDKSessionManager", return_value=mock_manager),
            patch("speckit_auto.orchestrator.run_git_commit", new_callable=AsyncMock),
            patch("speckit_auto.orchestrator.parse_tasks_file", return_value=[]),
            patch("speckit_auto.orchestrator.should_run_gate", return_value=False),
        ):
            orch = Orchestrator(state, project_dir)
            final_state = await orch.run()

        assert final_state.status == "completed"
        assert "SPECIFY" in final_state.phases_completed
        assert "COMPLETE" in final_state.phases_completed

    @pytest.mark.asyncio
    async def test_state_persisted_at_each_transition(self, project_dir):
        """State should be saved after each phase transition."""
        state = _make_state(project_dir)
        save_state(state, project_dir)

        mock_manager = _mock_session_manager()

        with (
            patch("speckit_auto.orchestrator.SDKSessionManager", return_value=mock_manager),
            patch("speckit_auto.orchestrator.run_git_commit", new_callable=AsyncMock),
            patch("speckit_auto.orchestrator.parse_tasks_file", return_value=[]),
            patch("speckit_auto.orchestrator.save_state") as mock_save,
            patch("speckit_auto.orchestrator.should_run_gate", return_value=False),
        ):
            orch = Orchestrator(state, project_dir)
            await orch.run()

        # Should be called multiple times (at least once per phase)
        assert mock_save.call_count >= len(PhaseID)

    @pytest.mark.asyncio
    async def test_session_management_between_groups(self, project_dir):
        """Fresh sessions should be created between phase groups."""
        state = _make_state(project_dir)
        save_state(state, project_dir)

        mock_manager = _mock_session_manager()

        with (
            patch("speckit_auto.orchestrator.SDKSessionManager", return_value=mock_manager),
            patch("speckit_auto.orchestrator.run_git_commit", new_callable=AsyncMock),
            patch("speckit_auto.orchestrator.parse_tasks_file", return_value=[]),
            patch("speckit_auto.orchestrator.should_run_gate", return_value=False),
        ):
            orch = Orchestrator(state, project_dir)
            await orch.run()

        # create_session should be called for each phase group change
        assert mock_manager.create_session.call_count >= 2

    @pytest.mark.asyncio
    async def test_error_sets_error_status(self, project_dir):
        """SDK error should set state to error."""
        state = _make_state(project_dir)
        save_state(state, project_dir)

        mock_manager = _mock_session_manager()
        mock_manager.query = AsyncMock(side_effect=RuntimeError("SDK failed"))

        with (
            patch("speckit_auto.orchestrator.SDKSessionManager", return_value=mock_manager),
            patch("speckit_auto.orchestrator.run_git_commit", new_callable=AsyncMock),
        ):
            orch = Orchestrator(state, project_dir)
            final_state = await orch.run()

        assert final_state.status == "error"
        assert final_state.error is not None


class TestOrchestratorResume:
    """T023: Integration tests for resume."""

    @pytest.mark.asyncio
    async def test_resume_skips_completed_phases(self, project_dir):
        """Resume should skip already-completed phases."""
        state = _make_state(
            project_dir,
            phase="PLAN",
            status="error",
            phases_completed=["SPECIFY", "CLARIFY"],
        )
        save_state(state, project_dir)

        mock_manager = _mock_session_manager()

        with (
            patch("speckit_auto.orchestrator.SDKSessionManager", return_value=mock_manager),
            patch("speckit_auto.orchestrator.run_git_commit", new_callable=AsyncMock),
            patch("speckit_auto.orchestrator.parse_tasks_file", return_value=[]),
            patch("speckit_auto.orchestrator.should_run_gate", return_value=False),
        ):
            orch = Orchestrator(state, project_dir)
            final_state = await orch.resume()

        assert final_state.status == "completed"
        # SPECIFY and CLARIFY should not be re-executed
        calls = [c[0][0] for c in mock_manager.create_session.call_args_list]
        assert "SPECIFY" not in calls
        assert "CLARIFY" not in calls

    @pytest.mark.asyncio
    async def test_resume_from_mid_workflow(self, project_dir):
        """Resume from mid-workflow should continue and complete."""
        state = _make_state(
            project_dir,
            phase="IMPLEMENT",
            status="paused",
            phases_completed=["SPECIFY", "CLARIFY", "PLAN", "TASKS", "ANALYZE"],
        )
        save_state(state, project_dir)

        mock_manager = _mock_session_manager()

        with (
            patch("speckit_auto.orchestrator.SDKSessionManager", return_value=mock_manager),
            patch("speckit_auto.orchestrator.run_git_commit", new_callable=AsyncMock),
            patch("speckit_auto.orchestrator.parse_tasks_file", return_value=[]),
            patch("speckit_auto.orchestrator.should_run_gate", return_value=False),
        ):
            orch = Orchestrator(state, project_dir)
            final_state = await orch.resume()

        assert final_state.status == "completed"
        assert "IMPLEMENT" in final_state.phases_completed
        assert "COMPLETE" in final_state.phases_completed


class TestOrchestratorGates:
    """T028: Integration tests for quality gate integration."""

    @pytest.mark.asyncio
    async def test_gate_failure_pauses_workflow(self, project_dir):
        """Gate failure in non-autonomous mode should pause workflow."""
        from speckit_auto.state import GateIssue, GateResult

        state = _make_state(project_dir, autonomous=False)
        save_state(state, project_dir)

        mock_manager = _mock_session_manager()
        fail_result = GateResult(
            phase="SPECIFY",
            passed=False,
            issues=[GateIssue(severity="error", description="Too vague")],
            attempt=1,
        )

        with (
            patch("speckit_auto.orchestrator.SDKSessionManager", return_value=mock_manager),
            patch("speckit_auto.orchestrator.run_git_commit", new_callable=AsyncMock),
            patch("speckit_auto.orchestrator.should_run_gate", return_value=True),
            patch(
                "speckit_auto.orchestrator.evaluate_gate",
                new_callable=AsyncMock,
                return_value=fail_result,
            ),
        ):
            orch = Orchestrator(state, project_dir)
            final_state = await orch.run()

        assert final_state.status == "paused"
        assert len(final_state.quality_gate_log) >= 1

    @pytest.mark.asyncio
    async def test_autonomous_retries_on_gate_failure(self, project_dir):
        """Autonomous mode should auto-retry on gate failure."""
        from speckit_auto.state import GateIssue, GateResult

        state = _make_state(project_dir, autonomous=True)
        save_state(state, project_dir)

        mock_manager = _mock_session_manager()
        fail_result = GateResult(
            phase="SPECIFY",
            passed=False,
            issues=[GateIssue(severity="error", description="Too vague")],
            attempt=1,
        )
        pass_result = GateResult(phase="SPECIFY", passed=True, issues=[], attempt=2)

        call_count = 0

        async def alternating_gate(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return fail_result
            return pass_result

        with (
            patch("speckit_auto.orchestrator.SDKSessionManager", return_value=mock_manager),
            patch("speckit_auto.orchestrator.run_git_commit", new_callable=AsyncMock),
            patch("speckit_auto.orchestrator.should_run_gate", return_value=True),
            patch("speckit_auto.orchestrator.evaluate_gate", side_effect=alternating_gate),
            patch("speckit_auto.orchestrator.parse_tasks_file", return_value=[]),
            patch("speckit_auto.orchestrator.build_correction_prompt", return_value="Fix it"),
        ):
            orch = Orchestrator(state, project_dir)
            final_state = await orch.run()

        assert final_state.status == "completed"
        assert len(final_state.quality_gate_log) >= 2
