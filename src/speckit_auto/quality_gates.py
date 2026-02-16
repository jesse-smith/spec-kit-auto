"""T029: Quality gate evaluation for post-phase validation."""

from __future__ import annotations

from speckit_auto.logging import get_logger
from speckit_auto.phases import PhaseID
from speckit_auto.state import GateIssue, GateResult

log = get_logger("quality_gates")

GATE_PHASES = {PhaseID.SPECIFY, PhaseID.PLAN, PhaseID.TASKS}

GATE_PROMPTS = {
    PhaseID.SPECIFY: (
        "Review the spec.md just generated. Check that it aligns with the feature "
        "description '{feature}'. Look for: vague requirements, missing acceptance "
        "criteria, unclear scope. Return JSON with 'passed' (bool) and 'issues' array."
    ),
    PhaseID.PLAN: (
        "Review the plan.md just generated. Check for: missing tech stack details, "
        "incomplete file structure, unaddressed requirements from spec.md. "
        "Return JSON with 'passed' (bool) and 'issues' array."
    ),
    PhaseID.TASKS: (
        "Review the tasks.md just generated. Check for: missing task IDs, tasks "
        "without file paths, unclear dependencies, insufficient granularity. "
        "Return JSON with 'passed' (bool) and 'issues' array."
    ),
}


def should_run_gate(phase: PhaseID) -> bool:
    """Check if a quality gate should run after this phase."""
    return phase in GATE_PHASES


async def _run_gate_query(
    phase: PhaseID, project_dir: str, feature: str
) -> dict:
    """Run the quality gate query via Claude SDK."""
    from claude_agent_sdk import ClaudeAgentOptions, query

    prompt_template = GATE_PROMPTS.get(phase, "")
    prompt = prompt_template.format(feature=feature)

    output_format = {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {
                "passed": {"type": "boolean"},
                "issues": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "severity": {"enum": ["error", "warning"]},
                            "description": {"type": "string"},
                            "suggestion": {"type": "string"},
                        },
                        "required": ["severity", "description"],
                    },
                },
            },
            "required": ["passed", "issues"],
        },
    }

    options = ClaudeAgentOptions(
        cwd=project_dir,
        output_format=output_format,
    )

    import json

    result_text = ""
    async for msg in query(prompt=prompt, options=options):
        if hasattr(msg, "content"):
            for block in msg.content:
                if hasattr(block, "text"):
                    result_text += block.text

    return json.loads(result_text) if result_text else {"passed": True, "issues": []}


async def evaluate_gate(
    phase: PhaseID,
    project_dir: str,
    feature: str,
    attempt: int,
) -> GateResult:
    """Evaluate a quality gate for the given phase."""
    log.info("Running quality gate for %s (attempt %d)", phase.value, attempt)

    response = await _run_gate_query(phase, project_dir, feature)

    issues = [
        GateIssue(
            severity=issue.get("severity", "warning"),
            description=issue.get("description", "Unknown issue"),
            suggestion=issue.get("suggestion"),
        )
        for issue in response.get("issues", [])
    ]

    result = GateResult(
        phase=phase.value,
        passed=response.get("passed", True),
        issues=issues,
        attempt=attempt,
    )

    log.info(
        "Gate result for %s: %s (%d issues)",
        phase.value,
        "PASS" if result.passed else "FAIL",
        len(issues),
    )
    return result


def build_correction_prompt(phase: PhaseID, issues: list[GateIssue]) -> str:
    """Build a correction prompt from gate issues for auto-retry."""
    lines = [
        f"The quality gate for {phase.value} found issues. Please fix them:",
        "",
    ]
    for i, issue in enumerate(issues, 1):
        lines.append(f"{i}. [{issue.severity.upper()}] {issue.description}")
        if issue.suggestion:
            lines.append(f"   Suggestion: {issue.suggestion}")
    lines.append("")
    lines.append(f"Re-run the {phase.value} phase with these corrections applied.")
    return "\n".join(lines)
