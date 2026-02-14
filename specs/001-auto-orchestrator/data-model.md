# Data Model: Autonomous Speckit Workflow Orchestrator

**Feature**: 001-auto-orchestrator | **Date**: 2026-02-13

## Entities

### WorkflowState

The central persistence entity. Serialized to `.speckit-auto/state.json` in the target project directory.

| Field | Type | Description |
|-------|------|-------------|
| `feature` | `str` | Original feature description provided by the user |
| `branch` | `str` | Git branch name (e.g., `042-add-user-auth`) |
| `phase` | `PhaseID` | Current phase identifier (enum value) |
| `phase_index` | `int` | For IMPLEMENT phases, the sub-phase index (0-based) |
| `total_implement_phases` | `int \| None` | Total count of implement sub-phases (set after tasks.md parsed) |
| `status` | `WorkflowStatus` | Current workflow status |
| `attempt_count` | `int` | Current retry attempt for the active phase (1-based, max 3) |
| `autonomous` | `bool` | Whether running in autonomous mode (auto-retry gates) |
| `group_session_id` | `str \| None` | Active session ID for current phase group (None between groups) |
| `quality_gate_log` | `list[GateResult]` | History of all quality gate evaluations |
| `error` | `ErrorInfo \| None` | Current error details if status is `error` |
| `started_at` | `datetime` | Workflow start timestamp (ISO 8601) |
| `last_updated` | `datetime` | Last state modification timestamp |
| `project_cwd` | `str` | Absolute path to target project directory |
| `phases_completed` | `list[PhaseID]` | Ordered list of completed phase IDs |

### PhaseID (Enum)

Ordered phases in the workflow pipeline.

| Value | Description | Group |
|-------|-------------|-------|
| `SPECIFY` | Generate feature specification | 1 |
| `CLARIFY` | Run clarification questions | 2 |
| `PLAN` | Generate implementation plan | 3 |
| `TASKS` | Generate task breakdown | 3 |
| `ANALYZE` | Cross-artifact consistency check | 4 |
| `IMPLEMENT` | Execute implementation (multi-sub-phase) | 5..N |
| `PR` | Create pull request | N+1 |
| `CI` | Monitor CI and fix failures | N+2 |
| `COMPLETE` | Merge and run completion | N+3 |

### WorkflowStatus (Enum)

| Value | Description | Valid Transitions From |
|-------|-------------|----------------------|
| `pending` | Initialized, not started | (initial state) |
| `running` | Actively executing a phase | `pending`, `paused`, `error` |
| `paused` | Quality gate failed, awaiting input | `running` |
| `error` | Execution failure, resumable | `running` |
| `completed` | All phases finished | `running` |
| `skipped` | Phase-level only: bypassed via skip | `running`, `paused` |

### GateResult

Quality gate evaluation result, stored in `quality_gate_log`.

| Field | Type | Description |
|-------|------|-------------|
| `phase` | `PhaseID` | Which phase this gate evaluated |
| `passed` | `bool` | Whether the gate passed |
| `issues` | `list[GateIssue]` | Specific issues found |
| `timestamp` | `datetime` | When the gate ran |
| `attempt` | `int` | Which attempt this was (1-3) |

### GateIssue

| Field | Type | Description |
|-------|------|-------------|
| `severity` | `"error" \| "warning"` | Issue severity |
| `description` | `str` | What's wrong |
| `suggestion` | `str \| None` | How to fix it |

### ErrorInfo

| Field | Type | Description |
|-------|------|-------------|
| `phase` | `PhaseID` | Phase where error occurred |
| `error_type` | `str` | Error classification (e.g., `auth_expired`, `sdk_error`, `git_error`) |
| `message` | `str` | Human-readable error description |
| `traceback` | `str \| None` | Python traceback if available |
| `timestamp` | `datetime` | When the error occurred |

### PhaseDefinition

In-memory configuration for each phase (not persisted).

| Field | Type | Description |
|-------|------|-------------|
| `id` | `PhaseID` | Phase identifier |
| `group` | `int` | Phase group number (shared sessions within group) |
| `prompt_template` | `str` | Slash command or prompt string template |
| `has_quality_gate` | `bool` | Whether a gate runs after this phase |
| `commits_artifacts` | `bool` | Whether to commit after this phase |
| `tools` | `list[str] \| None` | Tool restrictions (None = all tools) |

### LockFile

Minimal lock file at `.speckit-auto/lock`.

| Field | Type | Description |
|-------|------|-------------|
| `pid` | `int` | Process ID of lock holder |
| `started_at` | `datetime` | When the lock was acquired |
| `feature` | `str` | Feature description for identification |

## State Transitions

```
                    ┌─────────┐
                    │ pending │
                    └────┬────┘
                         │ start
                         ▼
              ┌──────► running ◄──────┐
              │          │ │          │
              │     gate │ │ error    │
              │   fail   │ │          │
              │          ▼ ▼          │
              │      ┌──────┐    ┌───┴──┐
              │      │paused│    │error │
              │      └──┬───┘    └───┬──┘
              │  resume │     resume │
              └─────────┘            │
              └──────────────────────┘
                         │
                    all phases done
                         │
                         ▼
                   ┌───────────┐
                   │ completed │
                   └───────────┘
```

## Validation Rules

- `attempt_count` must be 1-3; exceeding 3 transitions to `error`
- `phase_index` valid only when `phase == IMPLEMENT`; must be 0 ≤ index < `total_implement_phases`
- `group_session_id` cleared when transitioning between phase groups
- `phases_completed` is append-only; phases never removed
- `started_at` is immutable after initial set
- `last_updated` refreshed on every state write
- Lock file PID must match current process; stale locks (dead PID) are auto-cleared
