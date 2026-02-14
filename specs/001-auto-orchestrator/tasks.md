# Tasks: Autonomous Speckit Workflow Orchestrator

**Input**: Design documents from `/specs/001-auto-orchestrator/`
**Prerequisites**: plan.md (required), spec.md (required), research.md, data-model.md, contracts/

**Tests**: Included — TDD required per project CLAUDE.md (red-green-refactor).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/speckit_auto/`, `tests/` at repository root
- Paths follow plan.md structure

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization, packaging, and basic structure

- [ ] T001 Create project directory structure per plan.md: `src/speckit_auto/`, `tests/unit/`, `tests/integration/`, `tests/conftest.py`
- [ ] T002 Create `pyproject.toml` with dependencies (claude-agent-sdk>=0.1.0, click, pydantic), dev dependencies (pytest, pytest-asyncio, ruff), and `speckit-auto` console_scripts entry point
- [ ] T003 [P] Create `src/speckit_auto/__init__.py` with package version
- [ ] T004 [P] Configure ruff in `pyproject.toml` (linting and formatting rules for Python 3.11+)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core data models, enums, state persistence, logging, and infrastructure that ALL user stories depend on

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Tests for Foundation ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T005 [P] Unit tests for PhaseID enum ordering, WorkflowStatus enum, and PhaseDefinition in `tests/unit/test_phases.py` — test phase ordering, group membership, valid transitions
- [ ] T006 [P] Unit tests for WorkflowState pydantic model in `tests/unit/test_state.py` — test serialization/deserialization, validation rules (attempt_count 1-3, phase_index bounds), state file CRUD (create, read, update), and lock file management (acquire, release, stale PID detection)
- [ ] T007 [P] Unit tests for auth validation in `tests/unit/test_auth.py` — test Claude SDK credential check, `gh auth status` check, token TTL warning logic, missing auth handling

### Implementation for Foundation

- [ ] T008 [P] Implement PhaseID enum, WorkflowStatus enum, and PhaseDefinition dataclass in `src/speckit_auto/phases.py` — define all 9 phases (SPECIFY through COMPLETE), phase groups (per data-model.md), prompt templates, quality gate flags, and commit flags
- [ ] T009 [P] Implement pydantic models in `src/speckit_auto/state.py` — WorkflowState, GateResult, GateIssue, ErrorInfo, LockFile models per data-model.md and contracts/state-schema.json; include state file read/write to `.speckit-auto/state.json`, lock file acquire/release with atomic creation (O_CREAT|O_EXCL), stale PID detection
- [ ] T010 [P] Implement auth validation in `src/speckit_auto/auth.py` — read `~/.claude/settings.json` for proxy config, validate Claude SDK access (ANTHROPIC_AUTH_TOKEN → ANTHROPIC_API_KEY mapping per research R4), validate `gh auth status`, estimate JWT token TTL and warn if insufficient
- [ ] T011 [P] Implement logging infrastructure in `src/speckit_auto/logging.py` — configure Python `logging` module with structured output for phase transitions, gate results, errors, and timing per FR-018; provide a `get_logger()` factory used by all other modules
- [ ] T012 Implement shared test fixtures in `tests/conftest.py` — mock ClaudeSDKClient, temp state file directory, sample WorkflowState factories, mock auth responses

**Checkpoint**: Foundation ready — all data models, state persistence, auth validation, logging, and test infrastructure in place

---

## Phase 3: User Story 1 — Start a Full Autonomous Workflow (Priority: P1) 🎯 MVP

**Goal**: A developer runs `speckit-auto start "feature description"` and the tool orchestrates the entire speckit pipeline end-to-end, producing a merged PR.

**Independent Test**: Run the start command with a mocked SDK and verify all phases execute in order, state file updates correctly at each transition, artifacts are committed, PR is created, CI is monitored, and merge completes.

### Tests for User Story 1 ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T013 [P] [US1] Unit tests for tasks.md parser in `tests/unit/test_tasks_parser.py` — test phase heading extraction (`## Phase N:`), task item parsing (`- [ ] [T###]`), task ID extraction, dependency parsing, edge cases (empty file, malformed headings, missing task IDs)
- [ ] T014 [P] [US1] Unit tests for SDK session wrapper in `tests/unit/test_sdk_session.py` — test session creation with correct options (setting_sources, permission_mode, system_prompt preset per research R10), session lifecycle (create, query, close), env variable mapping (R4), error detection (auth failure per R9)
- [ ] T015 [P] [US1] Integration tests for orchestrator workflow in `tests/integration/test_orchestrator.py` — test full phase sequence with mocked SDK (SPECIFY→CLARIFY→PLAN→TASKS→ANALYZE→IMPLEMENT→PR→CI→COMPLETE), state transitions at each step, commit after each phase, phase group session management (fresh between groups, shared within)
- [ ] T016 [P] [US1] Integration tests for CLI start command in `tests/integration/test_cli.py` — test `start` command via Click test runner, precondition checks (dirty git, missing config, existing lock, auth failure), exit codes per contract, stdout/stderr output format

### Implementation for User Story 1

- [ ] T017 [P] [US1] Implement tasks.md parser in `src/speckit_auto/tasks_parser.py` — regex-based heading parser per research R7: extract phase headings (`^## Phase \d+:`), parse checklist items (`^- \[[ x]\]`), extract task IDs (`\[T\d+\]`), return structured list of implementation phases
- [ ] T018 [P] [US1] Implement SDK session wrapper in `src/speckit_auto/sdk_session.py` — ClaudeSDKClient lifecycle management per research R1: create sessions with `setting_sources=["user", "project"]` (R2), `permission_mode="acceptEdits"` default / `"bypassPermissions"` for autonomous (R3), `system_prompt` preset with phase-specific append (R10), env variable mapping for Databricks proxy (R4), error detection from AssistantMessage.error (R9)
- [ ] T019 [US1] Implement Click CLI group and `start` command in `src/speckit_auto/cli.py` — Click group with `start` subcommand accepting `description` argument and `--autonomous`/`--project-dir` options per CLI contract; precondition checks (clean git state FR-014, speckit config exists FR-021, no lock file FR-020, valid auth FR-013); generate feature branch name from description and create branch (`git checkout -b`); initialize WorkflowState and dispatch to orchestrator
- [ ] T020 [US1] Implement main orchestrator workflow loop in `src/speckit_auto/orchestrator.py` — phase dispatch loop iterating PhaseID order; for each phase: update state to running, create/reuse SDK session per phase group (fresh between groups FR-017), send phase prompt, handle response, commit artifacts if `commits_artifacts` flag set (FR-004), advance to next phase; parse tasks.md after TASKS phase to determine implement sub-phases (FR-008) — if parsing fails, apply standard retry logic (up to 3 attempts) and set `error` status if still unparseable (quality gates in US3 will later upgrade this to structured gate feedback); create PR after implementation (FR-010); monitor CI with retry (FR-011, up to 3 attempts) — on persistent CI failure after all attempts, set status to `error` with guidance on manual investigation and `speckit-auto resume` after fixing; merge and complete (FR-012); persist state after every transition (FR-002)
- [ ] T021 [US1] Implement phase execution retry logic in `src/speckit_auto/orchestrator.py` — up to 3 total attempts per phase (FR-019), attempt count tracked in state, reset on success or manual resume; on max attempts exceeded, set status to `error` and pause; auth error detection with specific re-auth guidance (FR-013)

**Checkpoint**: User Story 1 complete — `speckit-auto start` runs the full pipeline end-to-end with mocked SDK. All phases execute in order, state persists, artifacts commit, PR + CI + merge flow works.

---

## Phase 4: User Story 2 — Resume After Interruption (Priority: P2)

**Goal**: A developer resumes a paused or errored workflow with `speckit-auto resume`, picking up from the last completed phase.

**Independent Test**: Start a workflow, force-stop mid-phase, run resume, and verify it continues from the interrupted phase without re-running completed phases.

### Tests for User Story 2 ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T022 [P] [US2] Unit tests for resume state logic in `tests/unit/test_state.py` — test determining resume point from phases_completed list, validating resumable states (paused, error), rejecting non-resumable states (running, completed, pending), attempt count reset behavior on manual resume
- [ ] T023 [P] [US2] Integration tests for resume in `tests/integration/test_orchestrator.py` — test resuming from each possible phase (mid-IMPLEMENT, after gate failure, after error), verify completed phases are skipped, verify state file is re-locked on resume
- [ ] T024 [P] [US2] Integration tests for CLI resume command in `tests/integration/test_cli.py` — test `resume` via Click test runner, error when no state file exists, error when state is not resumable, exit codes per contract

### Implementation for User Story 2

- [ ] T025 [US2] Add `resume` subcommand to CLI in `src/speckit_auto/cli.py` — accepts `--project-dir` option, loads state file, validates resumable status, re-acquires lock, dispatches to orchestrator resume entry point
- [ ] T026 [US2] Implement resume logic in `src/speckit_auto/orchestrator.py` — read state file, determine next phase from `phases_completed`, reset attempt_count to 1 for fresh retry, re-establish SDK session for current phase group, continue main loop from resume point; handle gate failure resume (re-present issues, re-run phase with corrections FR-006)

**Checkpoint**: User Story 2 complete — interrupted workflows resume correctly from any phase without re-running completed work.

---

## Phase 5: User Story 3 — Quality Gate Review and Override (Priority: P2)

**Goal**: After key phases (SPECIFY, PLAN, TASKS), quality gates validate output. Failures pause the workflow with actionable feedback; autonomous mode auto-retries with correction prompts.

**Independent Test**: Provide a deliberately vague feature description, verify the post-SPECIFY gate fails, the workflow pauses with specific issues, and autonomous mode retries with corrections.

### Tests for User Story 3 ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T027 [P] [US3] Unit tests for quality gate logic in `tests/unit/test_quality_gates.py` — test gate evaluation (pass/fail), structured output parsing (GateResult with issues), gate runs after correct phases only (SPECIFY, PLAN, TASKS per FR-005), autonomous retry with correction prompt generation
- [ ] T028 [P] [US3] Integration tests for gate integration in `tests/integration/test_orchestrator.py` — test workflow pausing on gate failure (status → paused, FR-006), autonomous retry up to 3 attempts (FR-007), error status after 3 failed attempts even in autonomous mode, gate results logged to quality_gate_log

### Implementation for User Story 3

- [ ] T029 [US3] Implement quality gate evaluation in `src/speckit_auto/quality_gates.py` — gate definitions for post-SPECIFY (spec vs description alignment), post-PLAN (plan completeness), post-TASKS (task granularity and format); use `query()` with `output_format` JSON schema per research R6; structured GateResult/GateIssue output; correction prompt generation for auto-retry
- [ ] T030 [US3] Integrate quality gates into orchestrator in `src/speckit_auto/orchestrator.py` — after phases with `has_quality_gate` flag: run gate, if pass continue, if fail: in default mode set status to `paused` with gate details (FR-006); in autonomous mode auto-retry phase with correction prompt (FR-007) up to 3 total attempts, then set status to `error`; log all gate results to `quality_gate_log`; upgrade the tasks.md parse-failure fallback from US1 (T020) to use structured gate feedback

**Checkpoint**: User Story 3 complete — quality gates catch issues after key phases, pause with actionable feedback, and autonomous mode retries intelligently.

---

## Phase 6: User Story 4 — Check Workflow Status (Priority: P3)

**Goal**: A developer runs `speckit-auto status` to see current workflow progress.

**Independent Test**: Start a workflow, run `status` from another context, verify accurate phase/progress/elapsed time display.

### Tests for User Story 4 ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T031 [P] [US4] Integration tests for CLI status command in `tests/integration/test_cli.py` — test human-readable output format (phase, progress, elapsed time per contract), JSON output format (`--json` flag), no-workflow-found message, error state display

### Implementation for User Story 4

- [ ] T032 [US4] Add `status` subcommand to CLI in `src/speckit_auto/cli.py` — accepts `--project-dir` and `--json` options; reads state file, formats output per CLI contract (human-readable with phase/progress/elapsed or JSON); handles missing state file gracefully ("no active workflow"); exit codes per contract; must respond within 2s (SC-005)

**Checkpoint**: User Story 4 complete — status command provides accurate workflow visibility.

---

## Phase 7: User Story 5 — Skip a Phase (Priority: P3)

**Goal**: A developer runs `speckit-auto skip` to bypass the current phase and advance the workflow.

**Independent Test**: Pause at a phase or trigger an error, run skip, verify workflow advances to next phase.

### Tests for User Story 5 ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T033 [P] [US5] Integration tests for skip in `tests/integration/test_cli.py` — test skip advances to next phase from `paused` state, skip advances from `error` state, phase marked as `skipped` in state, workflow continues from next phase, error when workflow is in non-skippable state (`running`, `completed`, `pending`)

### Implementation for User Story 5

- [ ] T034 [US5] Add `skip` subcommand to CLI in `src/speckit_auto/cli.py` — accepts `--project-dir` option; validates skippable state (paused or error); marks current phase as `skipped`; advances to next phase; dispatches to orchestrator to continue; exit codes per contract
- [ ] T035 [US5] Implement skip logic in `src/speckit_auto/orchestrator.py` — set current phase status to `skipped` in phases_completed, advance phase pointer to next PhaseID, handle skip of IMPLEMENT sub-phases (advance to next sub-phase or next major phase if last sub-phase), clear error/gate failure state

**Checkpoint**: User Story 5 complete — skip provides an escape hatch for phases that need human override.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Verification and final hardening across all user stories

- [ ] T036 [P] Verify precondition consistency across all CLI entry points (`start`, `resume`, `skip`) — confirm dirty git check (FR-014), speckit config check (FR-021), and lock file handling (FR-020) are applied consistently; add any missing checks discovered during integration
- [ ] T037 Run full test suite (`pytest`) and linter (`ruff check .`) — ensure zero warnings and all tests pass
- [ ] T038 Run quickstart.md validation — verify install steps and all CLI commands work per quickstart guide

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion — BLOCKS all user stories
- **US1 (Phase 3)**: Depends on Foundational — core workflow must exist first
- **US2 (Phase 4)**: Depends on US1 — resume requires a working orchestrator to resume into
- **US3 (Phase 5)**: Depends on US1 — quality gates integrate into the existing orchestrator loop; upgrades US1's parse-failure fallback to structured gates
- **US4 (Phase 6)**: Depends on Foundational only — reads state file, no orchestrator dependency
- **US5 (Phase 7)**: Depends on US1 — skip modifies orchestrator state and continues workflow
- **Polish (Phase 8)**: Depends on all user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Depends on Foundational (Phase 2) — no other story dependencies
- **User Story 2 (P2)**: Depends on US1 — resume builds on the orchestrator loop
- **User Story 3 (P2)**: Depends on US1 — gates hook into the orchestrator loop
- **User Story 4 (P3)**: Depends on Foundational only — independent state reader
- **User Story 5 (P3)**: Depends on US1 — skip modifies orchestrator behavior

### Within Each User Story

- Tests MUST be written and FAIL before implementation (TDD)
- Models/parsers before services/orchestrator
- Core implementation before integration points
- Story complete before moving to next priority

### Parallel Opportunities

- All Setup tasks T003-T004 can run in parallel
- All Foundation tests T005-T007 can run in parallel
- All Foundation implementations T008-T011 can run in parallel
- All US1 tests T013-T016 can run in parallel
- US1 implementations T017-T018 (parser + SDK wrapper) can run in parallel
- US4 (Phase 6) can run in parallel with US2 or US3 since it only reads state
- All Polish tasks T036 can run in parallel

---

## Parallel Example: User Story 1

```bash
# Launch all tests for US1 together:
Task: "Unit tests for tasks.md parser in tests/unit/test_tasks_parser.py"
Task: "Unit tests for SDK session wrapper in tests/unit/test_sdk_session.py"
Task: "Integration tests for orchestrator in tests/integration/test_orchestrator.py"
Task: "Integration tests for CLI start in tests/integration/test_cli.py"

# Launch parser + SDK wrapper in parallel:
Task: "Implement tasks.md parser in src/speckit_auto/tasks_parser.py"
Task: "Implement SDK session wrapper in src/speckit_auto/sdk_session.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL — blocks all stories)
3. Complete Phase 3: User Story 1
4. **STOP and VALIDATE**: Test US1 independently — full workflow with mocked SDK
5. Deploy/demo if ready

### Incremental Delivery

1. Setup + Foundational → Foundation ready
2. Add User Story 1 → Test independently → MVP! (single-command workflow)
3. Add User Story 2 → Test independently → Resilient (resume works)
4. Add User Story 3 → Test independently → Safe (quality gates catch errors)
5. Add User Story 4 → Test independently → Observable (status visibility)
6. Add User Story 5 → Test independently → Flexible (skip escape hatch)
7. Polish → Production-ready

### Parallel Team Strategy

With multiple developers:

1. Team completes Setup + Foundational together
2. Once US1 is done:
   - Developer A: User Story 2 (resume)
   - Developer B: User Story 3 (quality gates)
   - Developer C: User Story 4 (status) — can start after Foundational
3. User Story 5 after US1 is complete
4. Polish after all stories done

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Each user story should be independently completable and testable
- TDD enforced: write tests first, verify they fail, then implement
- Commit after each task or logical group (per CLAUDE.md commit granularity)
- Stop at any checkpoint to validate story independently
