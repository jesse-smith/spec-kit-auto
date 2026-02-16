"""T027: Unit tests for quality gate logic."""

from unittest.mock import AsyncMock, patch

import pytest

from speckit_auto.phases import PhaseID
from speckit_auto.state import GateResult


class TestQualityGates:
    """Test quality gate evaluation."""

    def test_gate_phases(self):
        """Only SPECIFY, PLAN, TASKS should have quality gates."""
        from speckit_auto.quality_gates import GATE_PHASES

        assert PhaseID.SPECIFY in GATE_PHASES
        assert PhaseID.PLAN in GATE_PHASES
        assert PhaseID.TASKS in GATE_PHASES
        assert PhaseID.CLARIFY not in GATE_PHASES
        assert PhaseID.IMPLEMENT not in GATE_PHASES

    @pytest.mark.asyncio
    async def test_gate_pass_result(self):
        """A passing gate should return GateResult with passed=True."""
        from speckit_auto.quality_gates import evaluate_gate

        mock_response = {
            "passed": True,
            "issues": [],
        }

        with patch(
            "speckit_auto.quality_gates._run_gate_query",
            new_callable=AsyncMock,
            return_value=mock_response,
        ):
            result = await evaluate_gate(PhaseID.SPECIFY, "/tmp/project", "test feature", 1)

        assert isinstance(result, GateResult)
        assert result.passed is True
        assert result.issues == []

    @pytest.mark.asyncio
    async def test_gate_fail_result(self):
        """A failing gate should return GateResult with issues."""
        from speckit_auto.quality_gates import evaluate_gate

        mock_response = {
            "passed": False,
            "issues": [
                {"severity": "error", "description": "Spec is too vague"},
                {"severity": "warning", "description": "Missing edge cases"},
            ],
        }

        with patch(
            "speckit_auto.quality_gates._run_gate_query",
            new_callable=AsyncMock,
            return_value=mock_response,
        ):
            result = await evaluate_gate(PhaseID.SPECIFY, "/tmp/project", "test feature", 1)

        assert result.passed is False
        assert len(result.issues) == 2
        assert result.issues[0].severity == "error"

    def test_correction_prompt_generation(self):
        """Correction prompt should include gate issues."""
        from speckit_auto.quality_gates import build_correction_prompt
        from speckit_auto.state import GateIssue

        issues = [
            GateIssue(severity="error", description="Spec too vague", suggestion="Add details"),
        ]
        prompt = build_correction_prompt(PhaseID.SPECIFY, issues)
        assert "Spec too vague" in prompt
        assert "Add details" in prompt

    def test_gate_runs_only_for_gate_phases(self):
        """should_run_gate should return False for non-gate phases."""
        from speckit_auto.quality_gates import should_run_gate

        assert should_run_gate(PhaseID.SPECIFY) is True
        assert should_run_gate(PhaseID.PLAN) is True
        assert should_run_gate(PhaseID.TASKS) is True
        assert should_run_gate(PhaseID.CLARIFY) is False
        assert should_run_gate(PhaseID.CI) is False
