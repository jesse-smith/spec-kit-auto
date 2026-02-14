# Research: Autonomous Speckit Workflow Orchestrator

**Feature**: 001-auto-orchestrator | **Date**: 2026-02-13

## R1: Claude Agent SDK Session Management

**Decision**: Use `ClaudeSDKClient` (stateful bidirectional client) rather than `query()` (stateless one-shot).

**Rationale**: The orchestrator needs session resume for phase groups, dynamic model switching for cost-efficient compaction, and the ability to interrupt long-running phases. `ClaudeSDKClient` supports all of these; `query()` does not.

**Alternatives considered**:
- `query()` — simpler API but no resume, no mid-conversation model switch, no interrupt. Would require fresh sessions for every phase with no intra-group context sharing.
- CLI subprocess — original approach considered; rejected because SDK gives direct access to session lifecycle, avoids subprocess overhead, and enables structured output.

**Key API patterns**:
```python
async with ClaudeSDKClient(options=ClaudeAgentOptions(
    setting_sources=["user", "project"],
    cwd="/path/to/target-project",
    permission_mode="acceptEdits",
    system_prompt={"type": "preset", "preset": "claude_code"},
)) as client:
    await client.query("/speckit.specify 'add user auth'")
    async for msg in client.receive_response():
        if isinstance(msg, ResultMessage):
            session_id = msg.session_id
```

## R2: Slash Command Loading

**Decision**: Use `setting_sources=["user", "project"]` on every session to load `.claude/commands/` slash commands.

**Rationale**: Without `setting_sources`, no slash commands are available — this is the SDK's default behavior (isolated mode). The orchestrator depends entirely on speckit slash commands.

**Alternatives considered**:
- Embedding slash command content directly as prompt strings — viable but fragile, would break on command updates.
- `setting_sources=["user", "project", "local"]` — unnecessary; local settings are gitignored overrides not needed for automation.

## R3: Permission Mode for Autonomous Operation

**Decision**: Use `permission_mode="acceptEdits"` as default. Provide `"bypassPermissions"` only when `--autonomous` flag is set.

**Rationale**: `acceptEdits` auto-approves file operations (the bulk of speckit work) while still prompting for potentially dangerous operations like `git push --force`. For fully autonomous mode, `bypassPermissions` removes all prompts. The `can_use_tool` callback is available as a future refinement for fine-grained control but adds complexity not needed for v1.

**Alternatives considered**:
- `"default"` — would prompt for file edits, blocking automation.
- `"bypassPermissions"` always — too permissive for default mode; `acceptEdits` is safer.
- `can_use_tool` callback — powerful but requires streaming mode (AsyncIterable prompt), adds complexity. Reserved for future.

## R4: Auth and Databricks Proxy

**Decision**: At startup, read `~/.claude/settings.json` to extract proxy config. Copy `ANTHROPIC_AUTH_TOKEN` → `ANTHROPIC_API_KEY` in the SDK's `env` dict. Validate with `gh auth status` for GitHub operations.

**Rationale**: The Claude Agent SDK expects `ANTHROPIC_API_KEY` but the Databricks proxy uses `ANTHROPIC_AUTH_TOKEN`. The SDK's `env` parameter lets us set this without polluting the user's environment.

**Key implementation**:
```python
options = ClaudeAgentOptions(
    env={
        "ANTHROPIC_API_KEY": token_from_settings,
        "ANTHROPIC_BASE_URL": base_url_from_settings,
    }
)
```

**Token TTL check**: Parse JWT expiry from the auth token (if JWT format), compare against estimated workflow duration (~30-60 min). Warn if insufficient. If token is opaque, skip TTL check and rely on runtime error detection.

**Alternatives considered**:
- Setting environment variables globally — pollutes user env, not isolated.
- Prompting user to set `ANTHROPIC_API_KEY` manually — poor UX, defeats automation.

## R5: Compact Strategy Between Phases

**Decision**: No explicit compact API exists. Use `ClaudeSDKClient.set_model()` to switch to a cheaper model before sending a lightweight "summarize context" prompt, then switch back. Alternatively, rely on auto-compaction (triggered when context approaches limits).

**Rationale**: The SDK has no `compact()` method — compaction is managed internally by the CLI runtime. The `PreCompact` hook fires before auto-compaction but doesn't let us trigger it. For explicit context management, we use fresh sessions between phase groups (the primary mechanism) and let auto-compaction handle within-group growth.

**Alternatives considered**:
- Sending `/compact` as a prompt string — may work but is undocumented for SDK usage. Needs validation during implementation.
- Forking sessions (`fork_session=True`) — creates a new session branched from current state. Could be used for lightweight gates without polluting the main session context.

## R6: Quality Gate Implementation

**Decision**: Quality gates run as separate `query()` calls (stateless) with restricted tools and `output_format` for structured JSON responses.

**Rationale**: Gates are lightweight, stateless reviews that don't need session context. Using `query()` keeps them simple and isolated. The `output_format` parameter ensures we get a parseable pass/fail result with structured issues.

**Gate schema**:
```python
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
                        "suggestion": {"type": "string"}
                    },
                    "required": ["severity", "description"]
                }
            }
        },
        "required": ["passed", "issues"]
    }
}
```

**Alternatives considered**:
- Running gates within the phase session — pollutes context, makes it harder to retry the phase cleanly.
- Using `can_use_tool` to restrict gate tools — overkill; just set `tools` in options.

## R7: tasks.md Parsing Strategy

**Decision**: Parse tasks.md using a heading-based parser. Phase headings (## Phase N: Title) define phase boundaries. Individual tasks are markdown checklist items (`- [ ] [ID] Description`).

**Rationale**: The speckit tasks template uses a consistent heading structure (`## Phase N: ...`) with checklist items. A regex-based parser is sufficient and avoids adding a markdown AST dependency.

**Parsing heuristics**:
- Phase heading: `^## Phase \d+:` or `^## \d+\.`
- Task item: `^- \[[ x]\]`
- Task ID: `\[T\d+\]` pattern within task text
- Dependencies: `(depends: T\d+(, T\d+)*)` or `(after T\d+)`

**Alternatives considered**:
- Full markdown AST parsing (mistune, markdown-it-py) — heavier dependency for simple structure.
- Requiring strict JSON task format — changes speckit output format, breaks compatibility.

## R8: State File and Lock Management

**Decision**: JSON state file at `.speckit-auto/state.json`. Lock file at `.speckit-auto/lock`. Both in a `.speckit-auto/` directory at the target project root (not the speckit-auto tool's own directory).

**Rationale**: State belongs to the target project's workflow, not to the orchestrator tool. `.speckit-auto/` is gitignored and project-scoped. JSON is native Python, no extra deps, human-readable for debugging.

**Lock strategy**: Create lock atomically (os.open with O_CREAT|O_EXCL). Store PID and timestamp. Check if PID is still alive on stale lock detection. Clear on completion or error.

**Alternatives considered**:
- SQLite — overkill for single-workflow state.
- YAML — requires PyYAML dependency for no benefit over JSON.
- File-based per-phase state (one file per phase) — harder to reason about atomicity.

## R9: Error Detection and Auth Expiry

**Decision**: Check `AssistantMessage.error` field for `"authentication_failed"` errors. Also check `ResultMessage.is_error`. On auth failure, pause with error status and provide re-auth instructions.

**Rationale**: The SDK surfaces auth errors via `AssistantMessage.error` with typed error strings (`"authentication_failed"`, `"billing_error"`, `"rate_limit"`, etc.). This is the reliable detection mechanism.

**Error handling flow**:
1. Catch `AssistantMessage` with `error == "authentication_failed"`
2. Set state to `error` with auth-specific message
3. Log re-auth instructions: `gh auth refresh` for GitHub, re-run Databricks auth for Claude
4. Standard retry logic (3 total attempts) applies before pausing

## R10: System Prompt Configuration

**Decision**: Use the `claude_code` system prompt preset with appended orchestrator-specific instructions.

**Rationale**: The SDK does NOT include the Claude Code system prompt by default. Without it, the agent lacks tool knowledge, safety guidelines, and formatting. The preset provides the full system prompt, and `append` lets us add orchestrator context (current phase, feature description, constraints).

```python
system_prompt={
    "type": "preset",
    "preset": "claude_code",
    "append": f"You are executing phase '{phase_name}' of an automated speckit workflow for feature: {feature_desc}. Follow the slash command instructions exactly."
}
```
