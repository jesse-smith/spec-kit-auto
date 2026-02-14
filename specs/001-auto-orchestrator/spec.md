# Feature Specification: Autonomous Speckit Workflow Orchestrator

**Feature Branch**: `001-auto-orchestrator`
**Created**: 2026-02-13
**Status**: Draft
**Input**: User description: "A Python CLI tool (speckit-auto) that orchestrates the full speckit workflow (specify, clarify, plan, tasks, analyze, implement, PR, CI, merge, complete) autonomously via the Claude Agent SDK, reducing ~15-20 manual interactions per feature to a single command."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start a Full Autonomous Workflow (Priority: P1)

A developer has a feature idea they want to take from description to merged PR. They invoke `speckit-auto start "add user authentication"` from the target project directory. The tool automatically runs through all speckit phases: generating a spec, running clarification, creating a plan, generating tasks, analyzing for consistency, implementing each phase, creating a PR, waiting for CI, and merging. The developer can walk away and return to find a completed, merged feature branch.

**Why this priority**: This is the core value proposition. Without end-to-end orchestration, the tool has no reason to exist. It eliminates the 15-20 manual interactions currently required per feature.

**Independent Test**: Can be fully tested by running the start command against a real project with a simple feature description and verifying that all speckit phases execute in order, producing the expected artifacts (spec.md, plan.md, tasks.md, implementation code, PR).

**Acceptance Scenarios**:

1. **Given** a project directory with speckit configured and valid authentication, **When** the user runs `speckit-auto start "add user authentication"`, **Then** the tool creates a feature branch, generates a spec, runs clarification, creates a plan, generates tasks, analyzes artifacts, implements all phases, commits after each phase, creates a PR, waits for CI to pass, and merges the PR.
2. **Given** a running workflow, **When** each speckit phase completes, **Then** the tool commits the phase output before proceeding to the next phase.
3. **Given** a running workflow, **When** a phase produces output, **Then** a state file is updated with the current phase, status, and timestamps.

---

### User Story 2 - Resume After Interruption (Priority: P2)

A developer's workflow was interrupted (network failure, machine restart, or a quality gate flagged an issue). They return and run `speckit-auto resume` from the project directory. The tool reads the persisted state file, determines where it left off, and continues from that exact phase without re-running completed phases.

**Why this priority**: Long-running autonomous workflows will inevitably be interrupted. Without resume capability, any interruption means starting over, which defeats the purpose of automation.

**Independent Test**: Can be tested by starting a workflow, forcibly stopping it mid-phase, then running resume and verifying it picks up from the interrupted phase rather than restarting.

**Acceptance Scenarios**:

1. **Given** a state file showing the workflow stopped at phase "IMPLEMENT" (phase 3 of 5), **When** the user runs `speckit-auto resume`, **Then** the tool resumes implementation from phase 3 without re-running specify, clarify, plan, tasks, or analyze.
2. **Given** a state file showing a quality gate failure, **When** the user runs `speckit-auto resume`, **Then** the tool presents the gate failure details and re-runs the failed phase with corrections.
3. **Given** no state file exists in the project directory, **When** the user runs `speckit-auto resume`, **Then** the tool displays an error indicating no workflow in progress.

---

### User Story 3 - Quality Gate Review and Override (Priority: P2)

After the specify phase, the tool runs a lightweight quality review to check whether the generated spec accurately reflects the feature description. If the gate fails, the workflow pauses and notifies the developer with specific issues found. The developer can review the issues, make manual corrections, and resume, or configure the tool to auto-retry with correction prompts.

**Why this priority**: Autonomous execution without quality checks risks compounding errors across phases. A bad spec leads to a bad plan, bad tasks, and wasted implementation effort. Quality gates are the safety net.

**Independent Test**: Can be tested by providing a deliberately vague feature description that should trigger a quality gate failure, then verifying the workflow pauses with actionable feedback.

**Acceptance Scenarios**:

1. **Given** the specify phase has completed, **When** the quality gate runs, **Then** it reviews the spec against the original feature description and returns a structured pass/fail result with specific issues.
2. **Given** a quality gate has failed, **When** the state file is checked, **Then** it shows status `paused` with notes describing the specific quality gate issues.
3. **Given** the tool is running in autonomous mode (`--autonomous`), **When** a quality gate fails, **Then** the tool automatically retries the phase with a correction prompt rather than pausing.

---

### User Story 4 - Check Workflow Status (Priority: P3)

A developer wants to check on the progress of a running or paused workflow. They run `speckit-auto status` and see a summary: current phase, elapsed time, phases completed vs. remaining, and any errors or gate failures.

**Why this priority**: Visibility into the running process is important for developer trust and debugging, but the workflow functions without it.

**Independent Test**: Can be tested by starting a workflow, then running the status command from another terminal and verifying it displays accurate current-state information.

**Acceptance Scenarios**:

1. **Given** a workflow is running at phase "PLAN", **When** the user runs `speckit-auto status`, **Then** the tool displays the current phase, elapsed time, and progress (e.g., "Phase 3 of 10").
2. **Given** a workflow has completed successfully, **When** the user runs `speckit-auto status`, **Then** the tool displays "completed" status with total elapsed time.
3. **Given** no workflow exists, **When** the user runs `speckit-auto status`, **Then** the tool displays "no active workflow" message.

---

### User Story 5 - Skip a Phase (Priority: P3)

A developer determines that a particular phase is unnecessary or has already been handled manually. They run `speckit-auto skip` to advance past the current phase and continue the workflow.

**Why this priority**: Manual override capability provides an escape hatch when the autonomous system encounters edge cases that require human judgment.

**Independent Test**: Can be tested by pausing at a phase, running skip, and verifying the workflow advances to the next phase.

**Acceptance Scenarios**:

1. **Given** a workflow is paused at phase "CLARIFY", **When** the user runs `speckit-auto skip`, **Then** the tool advances to the "PLAN" phase and continues execution.
2. **Given** a workflow is in `error` state at phase "IMPLEMENT", **When** the user runs `speckit-auto skip`, **Then** the tool skips the failed implementation phase and advances to the next phase.

---

### Edge Cases

- When authentication expires mid-workflow, the system detects the auth error and attempts up to 3 total attempts, then pauses with `error` status and auth-specific re-authentication guidance. At startup, the system also warns if token TTL may be insufficient.
- When a dirty git state (uncommitted changes) exists, the system refuses to start a new workflow with a clear error listing the uncommitted files.
- When the target project has no speckit configuration, the system fails fast with a clear error listing what's missing and how to set up speckit.
- When a CI failure persists after the maximum attempt count (3 total attempts), the system sets status to `error` and pauses with guidance on how to investigate and fix CI failures manually before resuming.
- When tasks.md has an unexpected format, the system treats it as a quality gate failure: retries the tasks phase (up to 3 total attempts with correction prompts), then pauses if still unparseable.
- Concurrent workflow attempts are prevented by a lock file in the state directory. The system refuses to start if a lock exists and clears the lock on completion or error.

## Clarifications

### Session 2026-02-13

- Q: What are the valid workflow states and transitions? → A: Standard states: `pending`, `running`, `paused` (gate failure awaiting human input), `error` (execution failure), `completed`, `skipped` (per-phase status). Transitions: pending→running, running→paused, running→error, running→completed, paused→running (on resume), error→running (on resume with fix), any→skipped (on skip command).
- Q: What happens when a phase execution fails (not a gate failure)? → A: Up to 3 total attempts (1 initial + 2 retries) automatically, then set status to `error` and pause. Requires `resume` to retry after manual investigation.
- Q: How many auto-retries for quality gate failures in autonomous mode? → A: Up to 3 total attempts (1 initial + 2 retries) with correction prompts, consistent with phase failure attempt limit. After 3 failed attempts, pause even in autonomous mode.
- Q: How should auth expiry mid-workflow be handled? → A: Both: pre-validate token TTL at startup and warn if estimated workflow duration may exceed remaining token life, plus detect auth errors at point of failure and treat as phase error (3 total attempts, then pause with `error` status and auth-specific re-authentication guidance).
- Q: How should concurrent workflow attempts on the same project be prevented? → A: Lock file in the state directory. Create at workflow start, refuse to start if lock exists, clear on completion or error.
- Q: How does speckit-auto invoke each speckit phase? → A: Uses Claude Agent SDK directly — sends prompts containing slash command content/instructions to SDK sessions, giving direct control over session lifecycle, context compaction, and tool use.
- Q: What should happen when the target project has no speckit configuration? → A: Fail fast with a clear error listing what's missing and how to set up speckit.
- Q: What should happen when tasks.md has an unexpected format that can't be parsed? → A: Treat as quality gate failure — retry the tasks phase (up to 3 total attempts with correction prompts), then pause if still unparseable.
- Q: What format should the state file use? → A: JSON — native Python support, no extra dependencies, good for nested structures, widely toolable.
- Q: What is the minimum Python version and CLI framework? → A: Python 3.11+ with `click`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST orchestrate the full speckit workflow (specify, clarify, plan, tasks, analyze, implement, PR, CI, merge, complete) as a sequence of automated phases.
- **FR-002**: System MUST persist workflow state to a local JSON state file after each phase transition, recording current phase, status, timestamps, and session information.
- **FR-003**: System MUST resume a previously interrupted workflow from the last completed phase without re-executing completed phases.
- **FR-004**: System MUST commit generated artifacts after each major phase (specify, clarify, plan, tasks, analyze, each implement phase).
- **FR-005**: System MUST run quality gate reviews after key phases (post-specify, post-plan, post-tasks) to validate output before proceeding.
- **FR-006**: System MUST pause the workflow and surface specific issues when a quality gate fails, setting the state to `paused` with quality gate failure details.
- **FR-007**: System MUST support an autonomous mode that auto-retries failed quality gates with correction prompts instead of pausing, up to 3 total attempts (1 initial + 2 retries). After 3 failed attempts, the system MUST pause even in autonomous mode and set status to `error`.
- **FR-008**: System MUST parse the generated tasks.md to determine the number and structure of implementation phases. If parsing fails due to unexpected format, the system MUST treat this as a quality gate failure (retry tasks phase up to 3 total attempts with correction prompts, then pause if still unparseable).
- **FR-009**: System MUST execute each implementation phase as a separate Claude Agent SDK session to maintain clean context. All phase execution uses the SDK directly (not CLI subprocesses), sending prompts containing slash command content/instructions to SDK sessions.
- **FR-010**: System MUST create a pull request after all implementation phases complete and all pre-PR checks pass.
- **FR-011**: System MUST monitor CI status after PR creation and allow up to 3 total attempts (1 initial + 2 retries) to fix and re-push if CI fails.
- **FR-012**: System MUST merge the PR and run the speckit completion step after CI passes.
- **FR-013**: System MUST validate authentication credentials (Claude Agent SDK access and GitHub CLI) before starting any workflow. System MUST also estimate token TTL and warn if the remaining life may be insufficient for the full workflow. If auth expires mid-workflow, the system MUST detect the auth error, treat it as a phase error (standard 3 total attempts), and surface auth-specific re-authentication guidance when pausing.
- **FR-014**: System MUST refuse to start a new workflow if a dirty git state exists (uncommitted changes).
- **FR-015**: System MUST provide a CLI command to display current workflow status (phase, progress, elapsed time, errors).
- **FR-016**: System MUST provide a CLI command to skip the current phase and advance the workflow.
- **FR-017**: System MUST manage session lifecycle: use fresh sessions between phase groups and compact context within phase groups.
- **FR-018**: System MUST log all phase transitions, quality gate results, and errors for post-run debugging.
- **FR-019**: System MUST allow up to 3 total attempts (1 initial + 2 retries) for a failed phase before setting status to `error` and pausing the workflow. The attempt count resets when a phase completes successfully or when the user resumes manually.
- **FR-020**: System MUST use a lock file in the state directory to prevent concurrent workflow execution. The system MUST refuse to start a new workflow if a lock file exists, and MUST clear the lock file on workflow completion or when entering `error` status.
- **FR-021**: System MUST validate that the target project has speckit configuration before starting a workflow. If configuration is missing, the system MUST fail fast with an error listing what's missing and instructions for setting up speckit.

### Key Entities

- **Workflow**: A single end-to-end run from feature description to merged PR. Has a feature description, branch name, current phase, status, and timing information. Valid statuses: `pending` (initialized, not yet started), `running` (actively executing a phase), `paused` (quality gate failed, awaiting human input), `error` (execution failure, resumable), `completed` (all phases finished including merge). Individual phases also track a `skipped` status when bypassed via the skip command.
- **Phase**: A discrete step in the speckit pipeline (specify, clarify, plan, tasks, analyze, implement, PR, CI, complete). Each phase has an entry condition, execution prompt, and exit condition.
- **Phase Group**: A collection of related phases that share a session context. Phases within a group use compacted sessions; groups get fresh sessions.
- **Quality Gate**: A lightweight validation check that runs after a key phase. Reviews output against expectations and returns a structured pass/fail result.
- **State File**: A persistent JSON file recording workflow progress stored locally. Tracks phase, status, session IDs, retry counts, timestamps, and error information.
- **Implementation Phase**: A subset of the implement step, derived by parsing tasks.md. Each corresponds to one or more task groups that are implemented together.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A developer can take a feature from description to merged PR with a single command invocation, without any manual intervention in autonomous mode.
- **SC-002**: The total number of manual interactions per feature is reduced from 15-20 to 1 (start command) in the autonomous path, or 1-3 (start + gate reviews) in the default path.
- **SC-003**: An interrupted workflow can be resumed within 30 seconds of running the resume command, picking up from the exact phase where it stopped.
- **SC-004**: Quality gates validate generated specs against the original feature description, checking for: missing acceptance criteria, vague requirements, scope misalignment, and unaddressed edge cases.
- **SC-005**: The status command returns accurate, current information about any running or paused workflow within 2 seconds.
- **SC-006**: CI retry logic automatically re-runs failing checks and pushes fixes for lint, formatting, and test failures across up to 3 total attempts before pausing for human intervention.

## Assumptions

- The target project already has speckit configured with the necessary templates and slash commands.
- The Claude Agent SDK is available and accessible via the Databricks proxy authentication configured in `~/.claude/settings.json`. The orchestrator uses the SDK directly (not CLI subprocesses) to invoke all speckit phases, providing full control over session lifecycle, context compaction, and tool use.
- The user has `gh` (GitHub CLI) installed and authenticated for PR and CI operations.
- The target project uses a standard git workflow with a `main` branch as the default.
- The speckit slash commands (`/speckit.specify`, `/speckit.plan`, etc.) produce output in predictable, parseable formats.
- The `tasks.md` file uses a consistent heading structure that can be parsed to identify implementation phases.
- The user's machine remains available for the duration of the workflow (or the workflow will be resumed after interruption).
- Python 3.11+ is the minimum supported version. The CLI is built with `click`.
