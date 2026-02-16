"""T018: ClaudeSDKClient wrapper for session lifecycle management."""

from __future__ import annotations

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient

from speckit_auto.logging import get_logger

log = get_logger("sdk_session")


class SDKSessionManager:
    """Manages Claude SDK client sessions for the orchestrator.

    Handles session creation with correct options, environment mapping,
    system prompt configuration, and session lifecycle.
    """

    def __init__(
        self,
        cwd: str,
        env: dict[str, str],
        autonomous: bool = False,
    ):
        self._cwd = cwd
        self._env = env
        self._autonomous = autonomous
        self._client: ClaudeSDKClient | None = None

    async def create_session(self, phase_name: str, feature_desc: str) -> ClaudeSDKClient:
        """Create a new SDK session for the given phase."""
        if self._client is not None:
            await self.close_session()

        permission_mode = "bypassPermissions" if self._autonomous else "acceptEdits"

        options = ClaudeAgentOptions(
            cwd=self._cwd,
            setting_sources=["user", "project"],
            permission_mode=permission_mode,
            system_prompt={
                "type": "preset",
                "preset": "claude_code",
                "append": (
                    f"You are executing phase '{phase_name}' of an automated "
                    f"speckit workflow for feature: {feature_desc}. "
                    f"Follow the slash command instructions exactly."
                ),
            },
            env=self._env if self._env else None,
        )

        log.info("Creating SDK session for phase %s (permission=%s)", phase_name, permission_mode)
        self._client = ClaudeSDKClient(options=options)
        await self._client.connect(prompt=None)
        return self._client

    async def query(self, prompt: str) -> list:
        """Send a query and collect response messages."""
        if self._client is None:
            raise RuntimeError("No active session. Call create_session() first.")

        log.info("Sending prompt: %s", prompt[:80])
        await self._client.query(prompt)

        messages = []
        async for msg in self._client.receive_response():
            messages.append(msg)
        return messages

    async def close_session(self) -> None:
        """Close the current session."""
        if self._client is not None:
            log.info("Closing SDK session")
            await self._client.disconnect()
            self._client = None
