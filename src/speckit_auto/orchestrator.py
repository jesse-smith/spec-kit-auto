"""T020-T021: Main orchestrator workflow loop with phase dispatch and retry logic."""

from __future__ import annotations

import subprocess
import traceback
from pathlib import Path

from speckit_auto.logging import get_logger
from speckit_auto.phases import PHASE_DEFINITIONS, PhaseID, WorkflowStatus
from speckit_auto.quality_gates import (
    build_correction_prompt,
    evaluate_gate,
    should_run_gate,
)
from speckit_auto.sdk_session import SDKSessionManager
from speckit_auto.state import ErrorInfo, WorkflowState, save_state
from speckit_auto.tasks_parser import parse_tasks_file

log = get_logger("orchestrator")

MAX_ATTEMPTS = 3


async def run_git_commit(project_dir: Path, message: str) -> None:
    """Commit all changes with the given message."""
    subprocess.run(
        ["git", "add", "-A"],
        cwd=str(project_dir),
        capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-m", message, "--allow-empty"],
        cwd=str(project_dir),
        capture_output=True,
    )


class Orchestrator:
    """Drives the speckit workflow through all phases."""

    def __init__(self, state: WorkflowState, project_dir: Path):
        self._state = state
        self._project_dir = project_dir
        self._session_manager: SDKSessionManager | None = None
        self._current_group: int | None = None

    async def run(self) -> WorkflowState:
        """Execute the workflow from the current phase to completion."""
        from speckit_auto.auth import get_claude_env, load_claude_settings

        settings = load_claude_settings()
        claude_env = get_claude_env(settings)

        self._session_manager = SDKSessionManager(
            cwd=str(self._project_dir),
            env=claude_env,
            autonomous=self._state.autonomous,
        )

        phases = list(PhaseID)
        start_idx = 0

        # Find resume point if phases already completed
        if self._state.phases_completed:
            for i, phase in enumerate(phases):
                if phase.value not in self._state.phases_completed:
                    start_idx = i
                    break
            else:
                # All phases completed
                self._state.status = WorkflowStatus.COMPLETED
                save_state(self._state, self._project_dir)
                return self._state

        for phase in phases[start_idx:]:
            if phase.value in self._state.phases_completed:
                continue

            result = await self._execute_phase(phase)
            if result != "ok":
                # Phase failed or paused — stop iteration
                break

        if self._session_manager:
            await self._session_manager.close_session()

        # If all phases completed, mark workflow as completed
        all_phases = {p.value for p in PhaseID}
        if all_phases.issubset(set(self._state.phases_completed)):
            self._state.status = WorkflowStatus.COMPLETED
            save_state(self._state, self._project_dir)

        return self._state

    async def _execute_phase(self, phase: PhaseID) -> str:
        """Execute a single phase. Returns 'ok' on success, 'error'/'paused' on failure."""
        defn = PHASE_DEFINITIONS[phase]
        log.info("=== Phase: %s (group %d) ===", phase.value, defn.group)

        # Manage sessions between groups
        if defn.group != self._current_group:
            if self._session_manager and self._current_group is not None:
                await self._session_manager.close_session()
            await self._session_manager.create_session(phase.value, self._state.feature)
            self._current_group = defn.group
            self._state.group_session_id = f"group-{defn.group}"

        # Update state to running
        self._state.phase = phase.value
        self._state.status = WorkflowStatus.RUNNING
        self._state.attempt_count = 1
        save_state(self._state, self._project_dir)

        # Retry loop
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self._state.attempt_count = attempt
            save_state(self._state, self._project_dir)

            try:
                prompt = defn.prompt_template.format(feature=self._state.feature)
                messages = await self._session_manager.query(prompt)

                # Check for errors in response
                for msg in messages:
                    if getattr(msg, "is_error", False):
                        raise RuntimeError(f"SDK error in phase {phase.value}")

                # Phase succeeded
                log.info("Phase %s completed successfully", phase.value)

                # Post-TASKS: parse tasks.md to get implement sub-phases
                if phase == PhaseID.TASKS:
                    await self._parse_implement_phases()

                # Commit artifacts if phase requires it
                if defn.commits_artifacts:
                    await run_git_commit(
                        self._project_dir,
                        f"speckit-auto: {phase.value} phase complete",
                    )

                # Run quality gate if applicable
                if should_run_gate(phase):
                    gate_result = await evaluate_gate(
                        phase,
                        str(self._project_dir),
                        self._state.feature,
                        attempt,
                    )
                    self._state.quality_gate_log.append(gate_result)
                    save_state(self._state, self._project_dir)

                    if not gate_result.passed:
                        if not self._state.autonomous:
                            # Non-autonomous: pause
                            log.info("Gate failed for %s, pausing", phase.value)
                            self._state.status = WorkflowStatus.PAUSED
                            save_state(self._state, self._project_dir)
                            return "paused"
                        # Autonomous: retry with correction prompt
                        if attempt < MAX_ATTEMPTS:
                            correction = build_correction_prompt(
                                phase, gate_result.issues
                            )
                            log.info("Gate failed, auto-retrying with corrections")
                            await self._session_manager.query(correction)
                            continue
                        # Max attempts exceeded even in autonomous mode
                        self._state.status = WorkflowStatus.ERROR
                        self._state.error = ErrorInfo(
                            phase=phase.value,
                            error_type="gate_failure",
                            message="Quality gate failed after max attempts",
                        )
                        save_state(self._state, self._project_dir)
                        return "error"

                # Mark phase complete
                self._state.phases_completed.append(phase.value)
                self._state.error = None
                save_state(self._state, self._project_dir)
                return "ok"

            except Exception as e:
                log.error("Phase %s attempt %d failed: %s", phase.value, attempt, e)

                if attempt >= MAX_ATTEMPTS:
                    self._state.status = WorkflowStatus.ERROR
                    self._state.error = ErrorInfo(
                        phase=phase.value,
                        error_type="sdk_error",
                        message=str(e),
                        traceback=traceback.format_exc(),
                    )
                    save_state(self._state, self._project_dir)
                    return "error"

                log.info(
                    "Retrying phase %s (attempt %d/%d)",
                    phase.value, attempt + 1, MAX_ATTEMPTS,
                )

        return "error"  # Should not reach here

    async def _parse_implement_phases(self) -> None:
        """Parse tasks.md after TASKS phase to determine implement sub-phases."""
        tasks_path = self._project_dir / "specs"
        # Find tasks.md in specs directory
        for tasks_file in tasks_path.rglob("tasks.md"):
            content = tasks_file.read_text()
            phases = parse_tasks_file(content)
            impl_phases = [p for p in phases if "implement" in p.name.lower()]
            if impl_phases:
                self._state.total_implement_phases = len(impl_phases)
                self._state.phase_index = 0
                log.info("Found %d implementation phases", len(impl_phases))
            break

    async def resume(self) -> WorkflowState:
        """Resume workflow from the last completed phase."""
        self._state.status = WorkflowStatus.RUNNING
        self._state.attempt_count = 1
        self._state.error = None
        save_state(self._state, self._project_dir)
        return await self.run()
