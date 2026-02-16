"""T012: Shared test fixtures — mock SDK client, temp state, sample factories."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from speckit_auto.state import WorkflowState


@pytest.fixture
def project_dir(tmp_path: Path) -> Path:
    """Provide a temporary project directory with .specify/ config."""
    specify_dir = tmp_path / ".specify"
    specify_dir.mkdir()
    return tmp_path


@pytest.fixture
def sample_state(project_dir: Path) -> WorkflowState:
    """Create a sample WorkflowState for testing."""
    return WorkflowState(
        feature="add user auth",
        branch="042-add-user-auth",
        phase="SPECIFY",
        status="pending",
        autonomous=False,
        project_cwd=str(project_dir),
    )


@pytest.fixture
def running_state(project_dir: Path) -> WorkflowState:
    """Create a WorkflowState in running status."""
    return WorkflowState(
        feature="add user auth",
        branch="042-add-user-auth",
        phase="PLAN",
        status="running",
        autonomous=False,
        project_cwd=str(project_dir),
        phases_completed=["SPECIFY", "CLARIFY"],
    )


@pytest.fixture
def mock_sdk_client():
    """Create a mock ClaudeSDKClient."""
    client = AsyncMock()
    client.query = AsyncMock()

    # Mock receive_response to yield a ResultMessage
    result_msg = MagicMock()
    result_msg.is_error = False
    result_msg.session_id = "test-session-123"

    async def mock_receive():
        yield result_msg

    client.receive_response = mock_receive
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    return client


@pytest.fixture
def mock_auth_success(monkeypatch):
    """Mock successful auth validation."""
    monkeypatch.setattr(
        "speckit_auto.auth.validate_gh_auth",
        lambda: True,
    )
    monkeypatch.setattr(
        "speckit_auto.auth.load_claude_settings",
        lambda path=None: {"env": {"ANTHROPIC_API_KEY": "test-key"}},
    )
