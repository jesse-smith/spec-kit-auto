# Implementation Plan: Autonomous Speckit Workflow Orchestrator

**Branch**: `001-auto-orchestrator` | **Date**: 2026-02-13 | **Spec**: [spec.md](./spec.md)
**Input**: Feature specification from `/specs/001-auto-orchestrator/spec.md`

## Summary

A Python CLI tool (`speckit-auto`) that orchestrates the full speckit workflow (specify → clarify → plan → tasks → analyze → implement → PR → CI → complete (merge + cleanup)) autonomously via the Claude Agent SDK. Uses `ClaudeSDKClient` for stateful session management with hybrid session strategy: shared sessions within phase groups (compacted between steps) and fresh sessions between groups. Persists workflow state to a local JSON file, supports resume-on-interruption, quality gates between key phases, and configurable autonomous mode.

## Technical Context

**Language/Version**: Python 3.11+
**Primary Dependencies**: claude-agent-sdk (>=0.1.0), click (CLI framework), pydantic (state/config validation)
**Storage**: Local JSON state file (`.speckit-auto/state.json`), lock file (`.speckit-auto/lock`)
**Testing**: pytest, pytest-asyncio (SDK is async-first)
**Target Platform**: macOS/Linux (developer workstation)
**Project Type**: Single CLI application
**Performance Goals**: Phase transitions < 5s overhead; status command < 2s response
**Constraints**: Must work with Databricks proxy auth; must not require interactive terminal input
**Scale/Scope**: Single-user, single-workflow-at-a-time per project directory

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

The project constitution is currently a template with no ratified principles. No gates to enforce. This plan proceeds without constitution constraints but adopts these self-imposed principles from the user's CLAUDE.md:

- **TDD**: Red-green-refactor enforced. Tests written before implementation.
- **Commit Granularity**: One commit per logical task, not per file change.
- **Git Hygiene**: Verify correct branch before changes. Clean state required.

**Post-Phase 1 re-check**: N/A — no constitution violations possible with template constitution.

## Project Structure

### Documentation (this feature)

```text
specs/001-auto-orchestrator/
├── plan.md              # This file
├── research.md          # Phase 0: SDK validation, auth patterns, session strategy
├── data-model.md        # Phase 1: State file schema, phase definitions, config model
├── quickstart.md        # Phase 1: Developer setup and first-run guide
├── contracts/           # Phase 1: CLI interface contract, state file schema
│   ├── cli-interface.md
│   └── state-schema.json
└── tasks.md             # Phase 2 output (/speckit.tasks command)
```

### Source Code (repository root)

```text
src/
└── speckit_auto/
    ├── __init__.py          # Package init, version
    ├── cli.py               # Click CLI: start, resume, status, skip commands
    ├── orchestrator.py      # Main workflow loop, phase dispatch, retry logic
    ├── phases.py            # Phase definitions, prompts, phase groups
    ├── state.py             # State file read/write, lock management
    ├── quality_gates.py     # Gate definitions, review prompt templates
    ├── tasks_parser.py      # Parse tasks.md for implementation phases
    ├── auth.py              # Auth validation, env setup, token TTL check
    └── sdk_session.py       # ClaudeSDKClient wrapper, session lifecycle

tests/
├── conftest.py              # Shared fixtures (mock SDK, temp state files)
├── unit/
│   ├── test_state.py        # State file CRUD, lock management
│   ├── test_tasks_parser.py # tasks.md parsing edge cases
│   ├── test_phases.py       # Phase definitions, ordering, group membership
│   ├── test_auth.py         # Auth validation logic
│   ├── test_sdk_session.py  # SDK session wrapper lifecycle
│   └── test_quality_gates.py # Gate evaluation logic
└── integration/
    ├── test_orchestrator.py # Workflow transitions with mocked SDK
    └── test_cli.py          # Click CLI invocation tests
```

**Structure Decision**: Single project layout. This is a standalone CLI tool with no web/mobile components. The `src/` layout follows Python packaging best practices with a single `speckit_auto` package. Tests mirror source structure split into unit and integration.

## Complexity Tracking

> No constitution violations to justify. Self-imposed constraints are all satisfied by the design.
