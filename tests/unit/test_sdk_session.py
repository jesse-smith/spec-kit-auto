"""T014: Unit tests for SDK session wrapper."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from speckit_auto.sdk_session import SDKSessionManager


class TestSDKSessionManager:
    """Test SDK session wrapper lifecycle."""

    @pytest.mark.asyncio
    async def test_create_session_with_correct_options(self):
        """Session should be created with setting_sources and permission_mode."""
        with patch("speckit_auto.sdk_session.ClaudeSDKClient") as MockClient:
            mock_client = AsyncMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            MockClient.return_value = mock_client

            manager = SDKSessionManager(
                cwd="/tmp/project",
                env={"ANTHROPIC_API_KEY": "test"},
            )
            await manager.create_session("SPECIFY", "test feature")

            # Verify ClaudeSDKClient was called
            MockClient.assert_called_once()
            call_kwargs = MockClient.call_args
            options = call_kwargs[1].get("options") or call_kwargs[0][0]
            assert options.permission_mode == "acceptEdits"

    @pytest.mark.asyncio
    async def test_session_with_autonomous_mode(self):
        """Autonomous mode should use bypassPermissions."""
        with patch("speckit_auto.sdk_session.ClaudeSDKClient") as MockClient:
            mock_client = AsyncMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            MockClient.return_value = mock_client

            manager = SDKSessionManager(
                cwd="/tmp/project",
                env={"ANTHROPIC_API_KEY": "test"},
                autonomous=True,
            )
            await manager.create_session("SPECIFY", "test feature")

            call_kwargs = MockClient.call_args
            options = call_kwargs[1].get("options") or call_kwargs[0][0]
            assert options.permission_mode == "bypassPermissions"

    @pytest.mark.asyncio
    async def test_session_system_prompt_includes_phase(self):
        """System prompt should include current phase info."""
        with patch("speckit_auto.sdk_session.ClaudeSDKClient") as MockClient:
            mock_client = AsyncMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            MockClient.return_value = mock_client

            manager = SDKSessionManager(
                cwd="/tmp/project",
                env={},
            )
            await manager.create_session("PLAN", "add user auth")

            call_kwargs = MockClient.call_args
            options = call_kwargs[1].get("options") or call_kwargs[0][0]
            assert "PLAN" in options.system_prompt.get("append", "")

    @pytest.mark.asyncio
    async def test_close_session(self):
        """Closing session should disconnect the client."""
        with patch("speckit_auto.sdk_session.ClaudeSDKClient") as MockClient:
            mock_client = AsyncMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client.disconnect = AsyncMock()
            MockClient.return_value = mock_client

            manager = SDKSessionManager(cwd="/tmp/project", env={})
            await manager.create_session("SPECIFY", "test")
            await manager.close_session()
            mock_client.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_query_sends_prompt(self):
        """query() should send prompt to the client."""
        with patch("speckit_auto.sdk_session.ClaudeSDKClient") as MockClient:
            mock_client = AsyncMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)

            result_msg = MagicMock()
            result_msg.is_error = False

            async def mock_receive():
                yield result_msg

            mock_client.receive_response = mock_receive
            MockClient.return_value = mock_client

            manager = SDKSessionManager(cwd="/tmp/project", env={})
            await manager.create_session("SPECIFY", "test")
            await manager.query("/speckit.specify 'test'")

            mock_client.query.assert_called_once_with("/speckit.specify 'test'")
