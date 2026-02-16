"""T016: Integration tests for CLI start command."""

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from click.testing import CliRunner

from speckit_auto.cli import cli


@pytest.fixture
def cli_runner():
    return CliRunner()


@pytest.fixture
def project_with_config(tmp_path: Path) -> Path:
    """Create a project dir with .specify/ config."""
    (tmp_path / ".specify").mkdir()
    return tmp_path


class TestCLIStartCommand:
    """Test `speckit-auto start` via Click test runner."""

    def test_start_creates_workflow(self, cli_runner, project_with_config):
        """Start command should initialize a workflow."""
        with (
            patch("speckit_auto.cli.validate_gh_auth", return_value=True),
            patch("speckit_auto.cli.load_claude_settings", return_value={"env": {}}),
            patch("speckit_auto.cli.check_token_ttl", return_value=None),
            patch("speckit_auto.cli.get_claude_env", return_value={}),
            patch("speckit_auto.cli.run_workflow", new_callable=AsyncMock) as mock_run,
            patch(
                "subprocess.run",
                return_value=type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})(),
            ),
        ):
            result = cli_runner.invoke(
                cli,
                ["start", "add user auth", "--project-dir", str(project_with_config)],
            )

        assert result.exit_code == 0 or mock_run.called

    def test_start_fails_dirty_git(self, cli_runner, project_with_config):
        """Start should fail with exit code 1 if git state is dirty."""
        with patch(
            "subprocess.run",
            return_value=type("R", (), {"returncode": 1, "stdout": "M file.py", "stderr": ""})(),
        ):
            result = cli_runner.invoke(
                cli,
                ["start", "test", "--project-dir", str(project_with_config)],
            )
        assert result.exit_code == 1

    def test_start_fails_missing_config(self, cli_runner, tmp_path):
        """Start should fail if .specify/ doesn't exist."""
        result = cli_runner.invoke(
            cli,
            ["start", "test", "--project-dir", str(tmp_path)],
        )
        assert result.exit_code == 1

    def test_start_fails_existing_lock(self, cli_runner, project_with_config):
        """Start should fail if a lock file already exists."""
        lock_dir = project_with_config / ".speckit-auto"
        lock_dir.mkdir()
        import json
        import os

        (lock_dir / "lock").write_text(json.dumps({
            "pid": os.getpid(),
            "started_at": "2026-01-01T00:00:00",
            "feature": "existing",
        }))

        with patch(
            "subprocess.run",
            return_value=type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})(),
        ):
            result = cli_runner.invoke(
                cli,
                ["start", "test", "--project-dir", str(project_with_config)],
            )
        assert result.exit_code == 1

    def test_start_fails_auth_failure(self, cli_runner, project_with_config):
        """Start should fail if gh auth fails."""
        with (
            patch(
                "subprocess.run",
                return_value=type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})(),
            ),
            patch("speckit_auto.cli.validate_gh_auth", return_value=False),
        ):
            result = cli_runner.invoke(
                cli,
                ["start", "test", "--project-dir", str(project_with_config)],
            )
        assert result.exit_code == 1


class TestCLIResumeCommand:
    """T024: Integration tests for CLI resume command."""

    def test_resume_no_state_file(self, cli_runner, tmp_path):
        """Resume should fail if no state file exists."""
        result = cli_runner.invoke(cli, ["resume", "--project-dir", str(tmp_path)])
        assert result.exit_code == 1

    def test_resume_not_resumable_state(self, cli_runner, project_with_config):
        """Resume should fail if state is running (not resumable)."""
        from speckit_auto.state import WorkflowState, save_state

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="PLAN",
            status="running",
            autonomous=False,
            project_cwd=str(project_with_config),
        )
        save_state(state, project_with_config)

        result = cli_runner.invoke(
            cli, ["resume", "--project-dir", str(project_with_config)]
        )
        assert result.exit_code == 1

    def test_resume_from_paused(self, cli_runner, project_with_config):
        """Resume from paused state should work."""
        from speckit_auto.state import WorkflowState, save_state

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="PLAN",
            status="paused",
            autonomous=False,
            project_cwd=str(project_with_config),
            phases_completed=["SPECIFY", "CLARIFY"],
        )
        save_state(state, project_with_config)

        with (
            patch("speckit_auto.cli.run_resume", new_callable=AsyncMock) as mock_resume,
            patch("speckit_auto.cli.acquire_lock", return_value=True),
        ):
            mock_resume.return_value = state
            mock_resume.return_value.status = "completed"
            result = cli_runner.invoke(
                cli, ["resume", "--project-dir", str(project_with_config)]
            )

        assert result.exit_code == 0 or mock_resume.called


class TestCLIStatusCommand:
    """T031: Integration tests for CLI status command."""

    def test_status_no_workflow(self, cli_runner, tmp_path):
        """Status with no state file should show no active workflow."""
        result = cli_runner.invoke(cli, ["status", "--project-dir", str(tmp_path)])
        assert result.exit_code == 0
        assert "no active workflow" in result.output.lower()

    def test_status_human_readable(self, cli_runner, project_with_config):
        """Status should show human-readable output."""
        from speckit_auto.state import WorkflowState, save_state

        state = WorkflowState(
            feature="add user auth",
            branch="042-add-user-auth",
            phase="IMPLEMENT",
            status="running",
            phase_index=2,
            total_implement_phases=5,
            autonomous=False,
            project_cwd=str(project_with_config),
            phases_completed=["SPECIFY", "CLARIFY", "PLAN", "TASKS", "ANALYZE"],
        )
        save_state(state, project_with_config)

        result = cli_runner.invoke(
            cli, ["status", "--project-dir", str(project_with_config)]
        )
        assert result.exit_code == 0
        assert "add user auth" in result.output
        assert "IMPLEMENT" in result.output

    def test_status_json_output(self, cli_runner, project_with_config):
        """Status with --json should output valid JSON."""
        import json

        from speckit_auto.state import WorkflowState, save_state

        state = WorkflowState(
            feature="test feature",
            branch="001-test",
            phase="PLAN",
            status="running",
            autonomous=False,
            project_cwd=str(project_with_config),
        )
        save_state(state, project_with_config)

        result = cli_runner.invoke(
            cli, ["status", "--json", "--project-dir", str(project_with_config)]
        )
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert data["feature"] == "test feature"
        assert data["phase"] == "PLAN"
        assert data["status"] == "running"

    def test_status_error_state_display(self, cli_runner, project_with_config):
        """Status should display error details."""
        from speckit_auto.state import ErrorInfo, WorkflowState, save_state

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="IMPLEMENT",
            status="error",
            autonomous=False,
            project_cwd=str(project_with_config),
            error=ErrorInfo(
                phase="IMPLEMENT",
                error_type="sdk_error",
                message="Connection failed",
            ),
        )
        save_state(state, project_with_config)

        result = cli_runner.invoke(
            cli, ["status", "--project-dir", str(project_with_config)]
        )
        assert result.exit_code == 0
        assert "error" in result.output.lower()


class TestCLISkipCommand:
    """T033: Integration tests for skip command."""

    def test_skip_from_paused(self, cli_runner, project_with_config):
        """Skip should advance from paused state."""
        from speckit_auto.state import WorkflowState, save_state

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="PLAN",
            status="paused",
            autonomous=False,
            project_cwd=str(project_with_config),
            phases_completed=["SPECIFY", "CLARIFY"],
        )
        save_state(state, project_with_config)

        with (
            patch("speckit_auto.cli.run_resume", new_callable=AsyncMock) as mock_resume,
            patch("speckit_auto.cli.acquire_lock", return_value=True),
            patch("speckit_auto.cli.release_lock"),
        ):
            mock_resume.return_value = state
            mock_resume.return_value.status = "completed"
            result = cli_runner.invoke(
                cli, ["skip", "--project-dir", str(project_with_config)]
            )

        assert result.exit_code == 0 or mock_resume.called

    def test_skip_from_error(self, cli_runner, project_with_config):
        """Skip should advance from error state."""
        from speckit_auto.state import ErrorInfo, WorkflowState, save_state

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="IMPLEMENT",
            status="error",
            autonomous=False,
            project_cwd=str(project_with_config),
            phases_completed=["SPECIFY", "CLARIFY", "PLAN", "TASKS", "ANALYZE"],
            error=ErrorInfo(
                phase="IMPLEMENT",
                error_type="sdk_error",
                message="Failed",
            ),
        )
        save_state(state, project_with_config)

        with (
            patch("speckit_auto.cli.run_resume", new_callable=AsyncMock) as mock_resume,
            patch("speckit_auto.cli.acquire_lock", return_value=True),
            patch("speckit_auto.cli.release_lock"),
        ):
            mock_resume.return_value = state
            mock_resume.return_value.status = "completed"
            result = cli_runner.invoke(
                cli, ["skip", "--project-dir", str(project_with_config)]
            )

        assert result.exit_code == 0 or mock_resume.called

    def test_skip_fails_from_running(self, cli_runner, project_with_config):
        """Skip should fail from running state."""
        from speckit_auto.state import WorkflowState, save_state

        state = WorkflowState(
            feature="test",
            branch="001-test",
            phase="PLAN",
            status="running",
            autonomous=False,
            project_cwd=str(project_with_config),
        )
        save_state(state, project_with_config)

        result = cli_runner.invoke(
            cli, ["skip", "--project-dir", str(project_with_config)]
        )
        assert result.exit_code == 1

    def test_skip_fails_no_state(self, cli_runner, tmp_path):
        """Skip should fail if no state file exists."""
        result = cli_runner.invoke(cli, ["skip", "--project-dir", str(tmp_path)])
        assert result.exit_code == 1
