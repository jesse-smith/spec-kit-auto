"""T019: Click CLI group and commands for speckit-auto."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

import click

from speckit_auto.auth import (
    check_token_ttl,
    get_claude_env,
    load_claude_settings,
    validate_gh_auth,
)
from speckit_auto.logging import get_logger
from speckit_auto.state import (
    WorkflowState,
    acquire_lock,
    load_state,
    release_lock,
    save_state,
)

log = get_logger("cli")


def _error(category: str, message: str) -> None:
    """Print error to stderr and exit."""
    click.echo(f"Error: {category}: {message}", err=True)


def _check_clean_git(project_dir: Path) -> bool:
    """Check that git working tree is clean."""
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        capture_output=True,
        text=True,
        cwd=str(project_dir),
    )
    if result.returncode != 0:
        return False
    return result.stdout.strip() == ""


def _generate_branch_name(description: str) -> str:
    """Generate a feature branch name from the description."""
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", description.lower()).strip("-")[:50]
    return slug


async def run_workflow(state: WorkflowState, project_dir: Path) -> WorkflowState:
    """Run the orchestrator workflow."""
    from speckit_auto.orchestrator import Orchestrator

    orch = Orchestrator(state, project_dir)
    return await orch.run()


async def run_resume(state: WorkflowState, project_dir: Path) -> WorkflowState:
    """Resume the orchestrator workflow."""
    from speckit_auto.orchestrator import Orchestrator

    orch = Orchestrator(state, project_dir)
    return await orch.resume()


@click.group()
def cli():
    """speckit-auto: Autonomous speckit workflow orchestrator."""


@cli.command()
@click.argument("description")
@click.option("--autonomous/--no-autonomous", default=False, help="Enable fully autonomous mode.")
@click.option(
    "--project-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=".",
    help="Target project directory.",
)
def start(description: str, autonomous: bool, project_dir: Path):
    """Start a new autonomous workflow."""
    project_dir = project_dir.resolve()

    # Precondition: speckit config exists
    if not (project_dir / ".specify").exists():
        _error("config", "No .specify/ directory found. Is this a speckit project?")
        sys.exit(1)

    # Precondition: clean git state
    if not _check_clean_git(project_dir):
        _error("git", "Working tree has uncommitted changes. Commit or stash first.")
        sys.exit(1)

    # Precondition: no existing lock
    if not acquire_lock(project_dir, description):
        _error("state", "Another workflow is already running (lock file exists).")
        sys.exit(1)

    # Precondition: valid auth
    if not validate_gh_auth():
        release_lock(project_dir)
        _error("auth", "GitHub CLI not authenticated. Run `gh auth login` first.")
        sys.exit(1)

    # Load Claude settings and check token
    settings = load_claude_settings()
    claude_env = get_claude_env(settings)
    if api_key := claude_env.get("ANTHROPIC_API_KEY"):
        warning = check_token_ttl(api_key)
        if warning:
            click.echo(f"Warning: {warning}", err=True)

    # Generate branch name and create branch
    branch_name = _generate_branch_name(description)

    # Initialize state
    state = WorkflowState(
        feature=description,
        branch=branch_name,
        phase="SPECIFY",
        status="pending",
        autonomous=autonomous,
        project_cwd=str(project_dir),
    )
    save_state(state, project_dir)

    click.echo(f"Starting workflow: {description}")
    click.echo(f"Branch: {branch_name}")
    click.echo(f"Mode: {'autonomous' if autonomous else 'interactive'}")

    try:
        final_state = asyncio.run(run_workflow(state, project_dir))
        if final_state.status == "completed":
            click.echo("Workflow completed successfully!")
        elif final_state.status == "paused":
            click.echo("Workflow paused at quality gate. Use `speckit-auto resume` to continue.")
            sys.exit(2)
        elif final_state.status == "error":
            _error("phase", f"Workflow error at {final_state.phase}: {final_state.error}")
            sys.exit(2)
    except Exception as e:
        _error("phase", str(e))
        sys.exit(2)
    finally:
        release_lock(project_dir)


@cli.command()
@click.option(
    "--project-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=".",
    help="Target project directory.",
)
def resume(project_dir: Path):
    """Resume an interrupted or paused workflow."""
    project_dir = project_dir.resolve()

    # Load existing state
    state = load_state(project_dir)
    if state is None:
        _error("state", "No workflow state found. Nothing to resume.")
        sys.exit(1)

    # Validate resumable state
    from speckit_auto.phases import WorkflowStatus

    status = WorkflowStatus(state.status)
    if not status.is_resumable:
        _error("state", f"Workflow is in '{state.status}' state, which cannot be resumed.")
        sys.exit(1)

    # Re-acquire lock
    if not acquire_lock(project_dir, state.feature):
        _error("state", "Another workflow is already running (lock file exists).")
        sys.exit(1)

    click.echo(f"Resuming workflow: {state.feature}")
    click.echo(f"Resuming from phase: {state.phase}")

    try:
        final_state = asyncio.run(run_resume(state, project_dir))
        if final_state.status == "completed":
            click.echo("Workflow completed successfully!")
        elif final_state.status == "paused":
            click.echo("Workflow paused at quality gate. Use `speckit-auto resume` to continue.")
            sys.exit(2)
        elif final_state.status == "error":
            _error("phase", f"Workflow error at {final_state.phase}: {final_state.error}")
            sys.exit(2)
    except Exception as e:
        _error("phase", str(e))
        sys.exit(2)
    finally:
        release_lock(project_dir)


@cli.command()
@click.option(
    "--project-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=".",
    help="Target project directory.",
)
@click.option("--json", "json_output", is_flag=True, default=False, help="Output as JSON.")
def status(project_dir: Path, json_output: bool):
    """Display current workflow status."""
    import json
    from datetime import UTC, datetime

    project_dir = project_dir.resolve()
    state = load_state(project_dir)

    if state is None:
        if json_output:
            click.echo(json.dumps({"status": "no_workflow"}))
        else:
            click.echo("No active workflow found.")
        return

    if json_output:
        elapsed = (datetime.now(UTC) - state.started_at).total_seconds()
        data = {
            "feature": state.feature,
            "branch": state.branch,
            "phase": state.phase,
            "phase_index": state.phase_index,
            "total_implement_phases": state.total_implement_phases,
            "status": state.status,
            "elapsed_seconds": int(elapsed),
        }
        click.echo(json.dumps(data))
    else:
        elapsed = datetime.now(UTC) - state.started_at
        minutes, seconds = divmod(int(elapsed.total_seconds()), 60)

        phase_display = state.phase
        if state.phase == "IMPLEMENT" and state.total_implement_phases:
            idx = (state.phase_index or 0) + 1
            phase_display = f"IMPLEMENT ({idx}/{state.total_implement_phases})"

        click.echo(f"Feature: {state.feature}")
        click.echo(f"Branch:  {state.branch}")
        click.echo(f"Phase:   {phase_display}")
        click.echo(f"Status:  {state.status}")
        click.echo(f"Elapsed: {minutes}m {seconds}s")

        if state.status == "error" and state.error:
            click.echo(f"Error:   [{state.error.error_type}] {state.error.message}")


@cli.command()
@click.option(
    "--project-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=".",
    help="Target project directory.",
)
def skip(project_dir: Path):
    """Skip the current phase and advance the workflow."""
    project_dir = project_dir.resolve()

    state = load_state(project_dir)
    if state is None:
        _error("state", "No workflow state found. Nothing to skip.")
        sys.exit(1)

    from speckit_auto.phases import PhaseID, WorkflowStatus

    ws = WorkflowStatus(state.status)
    if not ws.is_skippable:
        _error("state", f"Workflow is in '{state.status}' state, which cannot be skipped.")
        sys.exit(1)

    # Mark current phase as skipped and advance
    current_phase = PhaseID(state.phase)
    state.phases_completed.append(current_phase.value)
    state.error = None

    next_phase = current_phase.next()
    if next_phase is None:
        state.status = WorkflowStatus.COMPLETED
        save_state(state, project_dir)
        click.echo(f"Skipped {current_phase.value}. Workflow complete.")
        return

    state.phase = next_phase.value
    state.status = WorkflowStatus.PAUSED  # Keep paused, let resume continue
    state.attempt_count = 1
    save_state(state, project_dir)

    click.echo(f"Skipped {current_phase.value}. Next phase: {next_phase.value}")

    # Re-acquire lock and continue
    if not acquire_lock(project_dir, state.feature):
        click.echo("Use `speckit-auto resume` to continue.")
        return

    try:
        final_state = asyncio.run(run_resume(state, project_dir))
        if final_state.status == "completed":
            click.echo("Workflow completed successfully!")
        elif final_state.status == "paused":
            click.echo("Workflow paused. Use `speckit-auto resume` to continue.")
            sys.exit(2)
        elif final_state.status == "error":
            _error("phase", f"Workflow error at {final_state.phase}")
            sys.exit(2)
    except Exception as e:
        _error("phase", str(e))
        sys.exit(2)
    finally:
        release_lock(project_dir)
