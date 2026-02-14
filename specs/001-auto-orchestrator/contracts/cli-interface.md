# CLI Interface Contract: speckit-auto

## Entry Point

`speckit-auto` — installed via `pyproject.toml` console_scripts entry point.

## Commands

### `speckit-auto start <description> [OPTIONS]`

Start a new autonomous workflow.

**Arguments**:
- `description` (required, string): Feature description in natural language.

**Options**:
- `--autonomous / --no-autonomous` (default: `--no-autonomous`): Enable fully autonomous mode (auto-retry quality gates instead of pausing).
- `--project-dir PATH` (default: current directory): Target project directory.

**Preconditions**:
- No active workflow (no lock file) in target project
- Clean git state (no uncommitted changes)
- Target project has speckit configuration (`.specify/` exists)
- Valid auth credentials (Claude SDK + `gh` CLI)

**Exit codes**:
- `0`: Workflow started successfully (or completed if autonomous)
- `1`: Precondition failure (dirty git, missing config, auth failure, lock exists)
- `2`: Phase execution error (workflow paused, use `resume` to continue)

**Stdout**: Progress messages, phase transitions, quality gate results.
**Stderr**: Errors, warnings, debug information.

---

### `speckit-auto resume [OPTIONS]`

Resume an interrupted or paused workflow.

**Options**:
- `--project-dir PATH` (default: current directory): Target project directory.

**Preconditions**:
- State file exists at `.speckit-auto/state.json`
- State status is `paused` or `error` (not `running` or `completed`)

**Exit codes**:
- `0`: Workflow resumed and completed (or re-paused at next gate)
- `1`: No state file found or invalid state for resume
- `2`: Phase execution error after resume

---

### `speckit-auto status [OPTIONS]`

Display current workflow status.

**Options**:
- `--project-dir PATH` (default: current directory): Target project directory.
- `--json / --no-json` (default: `--no-json`): Output as JSON instead of human-readable.

**Preconditions**: None (gracefully handles missing state file).

**Exit codes**:
- `0`: Status displayed successfully
- `1`: Error reading state

**Stdout (human-readable)**:
```
Feature: add user authentication
Branch:  042-add-user-auth
Phase:   IMPLEMENT (3/5)
Status:  running
Elapsed: 12m 34s
```

**Stdout (JSON)**:
```json
{
  "feature": "add user authentication",
  "branch": "042-add-user-auth",
  "phase": "IMPLEMENT",
  "phase_index": 2,
  "total_implement_phases": 5,
  "status": "running",
  "elapsed_seconds": 754
}
```

---

### `speckit-auto skip [OPTIONS]`

Skip the current phase and advance the workflow.

**Options**:
- `--project-dir PATH` (default: current directory): Target project directory.

**Preconditions**:
- State file exists
- State status is `paused` or `error`

**Exit codes**:
- `0`: Phase skipped, workflow advanced
- `1`: No state file or workflow not in skippable state

---

## Error Output Format

All errors written to stderr in format:
```
Error: <category>: <message>
```

Categories: `auth`, `git`, `config`, `state`, `phase`, `gate`, `ci`.
