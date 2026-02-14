# Quickstart: speckit-auto

## Prerequisites

- Python 3.11+
- `claude-agent-sdk` pip package (bundles Claude Code CLI)
- `gh` (GitHub CLI) installed and authenticated
- Target project has speckit configured (`.specify/` directory, `.claude/commands/`)
- Databricks proxy auth configured in `~/.claude/settings.json`

## Install

```bash
cd /path/to/spec-kit-auto
pip install -e ".[dev]"
```

## First Run

```bash
# Navigate to your target project
cd /path/to/my-project

# Start a fully autonomous workflow
speckit-auto start "add user authentication" --autonomous

# Or start with quality gate pauses (default)
speckit-auto start "add user authentication"
```

## Commands

| Command | Description |
|---------|-------------|
| `speckit-auto start "<description>"` | Start a new workflow |
| `speckit-auto start "<description>" --autonomous` | Start with auto-retry on gate failures |
| `speckit-auto resume` | Resume an interrupted or paused workflow |
| `speckit-auto status` | Check workflow progress |
| `speckit-auto skip` | Skip the current phase |

## What Happens

1. **SPECIFY** — Generates `spec.md` from your description, quality gate checks alignment
2. **CLARIFY** — Runs clarification questions, auto-answers from context
3. **PLAN** — Creates implementation plan
4. **TASKS** — Generates task breakdown, quality gate checks granularity
5. **ANALYZE** — Cross-artifact consistency check
6. **IMPLEMENT** — Executes each task phase (commits after each)
7. **PR** — Pushes branch, creates pull request
8. **CI** — Monitors CI, fixes failures (up to 3 attempts)
9. **COMPLETE** — Merges PR, runs speckit completion

## State and Recovery

- State saved to `.speckit-auto/state.json` in the target project
- Lock file at `.speckit-auto/lock` prevents concurrent runs
- Resume picks up from the last completed phase
- Add `.speckit-auto/` to `.gitignore`

## Configuration

The tool reads auth configuration from `~/.claude/settings.json`. No additional configuration file needed for v1.
