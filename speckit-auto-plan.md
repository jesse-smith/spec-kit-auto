# speckit-auto: Autonomous Speckit Workflow Orchestrator

## Brainstorming Summary

### Problem
The speckit workflow (specify → clarify → plan → tasks → analyze → implement → PR → CI → merge → complete) requires ~15-20 manual interactions per feature: invoking commands, committing, clearing context, re-invoking. The cognitive overhead and context-switching cost make it a prime automation target.

### Key Discovery: Claude Agent SDK
The Claude Agent SDK (`pip install claude-agent-sdk`) provides programmatic access to the same runtime as Claude Code CLI. Critical validated capabilities:

| Capability | Validated? | Detail |
|---|---|---|
| SDK connects via Databricks proxy | **Yes** | Uses `ANTHROPIC_BASE_URL` + `ANTHROPIC_AUTH_TOKEN` from `~/.claude/settings.json` |
| Custom slash commands as prompts | **Yes** | `/speckit.specify`, `/speckit.plan`, etc. work as prompt strings |
| Session capture + resume | **Yes** | `session_id` available on `ResultMessage`, `resume=` option works |
| Programmatic `/compact` | **Yes** | Sends `compact_boundary` event on resumed session |
| Programmatic `/clear` | **Yes** | Returns new init event |
| Model switching per query | **Supported** | `ClaudeAgentOptions(model="haiku")` — needs validation that compact uses specified model |
| Skill/command loading | **Yes** | `setting_sources=["user", "project"]` loads `.claude/commands/` |
| Full tool access (incl. Task) | **Yes** | Each `query()` is top-level, can spawn sub-agents (Explore, etc.) |

### Architecture Decision: Hybrid Session Management
- **Within a phase group**: Resume session + compact with haiku between steps (preserves relevant context cheaply)
- **Between phase groups**: Fresh session (clean context, no accumulation of stale summaries)

### Constraints Discovered
- **No nested sub-agents**: Sub-agents can't spawn sub-agents. Phases like `plan` and `implement` need full top-level sessions because they use Explore agents internally.
- **`/compact` model control**: Unvalidated whether `model="haiku"` in options controls the summarization model used by `/compact`. Needs a cost-comparison test before relying on this.
- **Databricks auth**: SDK needs `ANTHROPIC_API_KEY` env var (copy from `ANTHROPIC_AUTH_TOKEN`). Handled in auth setup.

---

## Proposed Design

### Overview
A Python CLI tool (`speckit-auto`) that orchestrates the full speckit workflow via the Claude Agent SDK. Each workflow phase is a separate `query()` call (or resumed session for grouped phases). State persists to a JSON file between phases. Quality gates run as lightweight review queries between key phases.

### Phase Groups
Phases within a group share a session (compacted between steps). Groups get fresh sessions.

```
Group 1: SPECIFY
  - speckit.specify [feature]
  - quality gate: review spec against original description
  - commit

Group 2: CLARIFY
  - speckit.clarify (auto-answer based on spec)
  - [optional] second clarify pass for lower-priority items
  - commit

Group 3: PLAN + TASKS
  - speckit.plan
  - commit
  - [compact]
  - speckit.tasks
  - quality gate: check task count / granularity
  - commit

Group 4: ANALYZE
  - speckit.analyze
  - address all flagged items
  - commit

Group 5..N: IMPLEMENT (one group per phase, or grouped if short)
  - speckit.implement [phase N]
  - commit
  - [loop until all phases done]

Group N+1: PR
  - pre-PR checks (test suite, linter)
  - push + create PR

Group N+2: CI
  - poll CI status
  - if failed: fix, re-push (retry up to 3x)
  - if passed: merge, cleanup branches

Group N+3: COMPLETE
  - switch to main
  - speckit.complete
```

### State File (`.speckit-auto/state.json`)
```json
{
  "feature": "add user authentication",
  "branch": "042-add-user-authentication",
  "phase": "IMPLEMENT",
  "phase_index": 2,
  "total_implement_phases": 5,
  "group_session_id": null,
  "status": "running",
  "quality_gate_log": [],
  "retry_count": 0,
  "started_at": "2026-02-13T10:00:00Z",
  "last_updated": "2026-02-13T10:45:00Z",
  "project_cwd": "/Users/jsmith79/Documents/Projects/Ongoing/dbmcp",
  "error": null
}
```

### Quality Gates
Lightweight `query()` calls with restricted tools (`Read`, `Glob`, `Grep` only) that review phase output. Return structured JSON via `output_format`.

- **Post-SPECIFY**: Does the spec match the feature description? Any misinterpretations?
- **Post-PLAN**: Is the plan excessively long (>N phases)? Does scope match spec?
- **Post-TASKS**: Are tasks appropriately granular? Excessive count?

Gate failure sets `status: "gate_failed"` with notes. Next run presents issues and waits for human input (or auto-retries with correction prompt if configured).

### Implement Loop
- Parse `tasks.md` to extract phase structure (phase headings + task counts)
- Heuristic for grouping: phases with ≤3 tasks and no file-creation tasks get combined
- Each implement group: fresh session, invoke `/speckit.implement` with phase specification, commit
- Track `phase_index` in state file for resume-on-failure

### Auth & Environment
- Load env from `~/.claude/settings.json` at startup
- Copy `ANTHROPIC_AUTH_TOKEN` → `ANTHROPIC_API_KEY` for SDK compatibility
- Unset `CLAUDECODE` env var to avoid nested session detection
- Validate `gh auth status` before any GitHub operations

### CLI Interface
```bash
# Start new workflow
speckit-auto start "add user authentication"

# Resume after interruption or gate failure
speckit-auto resume

# Check status
speckit-auto status

# Skip current phase (manual override)
speckit-auto skip

# Run in fully autonomous mode (no gate pauses)
speckit-auto start "feature" --autonomous
```

### Project Structure
```
speckit-auto/
├── pyproject.toml
├── src/
│   └── speckit_auto/
│       ├── __init__.py
│       ├── cli.py              # Click/Typer CLI entry point
│       ├── orchestrator.py     # Main workflow loop
│       ├── phases.py           # Phase definitions and prompts
│       ├── state.py            # State file management
│       ├── quality_gates.py    # Gate definitions and review prompts
│       ├── tasks_parser.py     # Parse tasks.md for implement phases
│       ├── auth.py             # Environment/auth setup
│       └── sdk_utils.py        # Wrapper around query() with logging
└── tests/
    ├── test_state.py
    ├── test_tasks_parser.py
    └── test_phases.py
```

### Open Items to Validate Before/During Build
1. **Haiku compact cost**: Run compact test with `model="haiku"`, compare `total_cost_usd` to opus compact. Confirms whether model param controls compact summarization model.
2. **speckit.clarify auto-answer**: Verify that the clarify command provides recommendations that can be auto-accepted without interactive input.
3. **tasks.md format**: Check actual tasks.md output format for reliable parsing.
4. **Permission mode**: Determine whether `permission_mode="bypassPermissions"` or `"acceptEdits"` is appropriate for autonomous operation.
5. **Error recovery**: Define behavior when a phase fails mid-execution (partial commits, dirty git state).

### Future: Speckit Extension
Once the standalone tool is stable, extract the orchestration logic into a speckit extension:
- Extension provides state management via speckit's config cascade
- Hook into `post-plan`, `post-tasks`, `post-implement` for automatic state advancement
- Register `/speckit.auto` as an extension command
- Publish to speckit catalog for community use
