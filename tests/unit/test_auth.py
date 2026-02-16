"""T007: Unit tests for auth validation."""

from unittest.mock import patch


class TestAuthValidation:
    """Test Claude SDK credential check, gh auth status, token TTL logic."""

    def test_validate_gh_auth_success(self):
        """gh auth status returning 0 means success."""
        from speckit_auto.auth import validate_gh_auth

        with patch("subprocess.run") as mock_run:
            mock_run.return_value.returncode = 0
            assert validate_gh_auth() is True

    def test_validate_gh_auth_failure(self):
        """gh auth status returning non-zero means failure."""
        from speckit_auto.auth import validate_gh_auth

        with patch("subprocess.run") as mock_run:
            mock_run.return_value.returncode = 1
            mock_run.return_value.stderr = "not logged in"
            assert validate_gh_auth() is False

    def test_validate_claude_auth_with_token(self, tmp_path):
        """Should find auth token from settings or environment."""
        from speckit_auto.auth import get_claude_env

        settings = {
            "env": {
                "ANTHROPIC_AUTH_TOKEN": "test-token-123",
                "ANTHROPIC_BASE_URL": "https://proxy.example.com",
            }
        }
        env = get_claude_env(settings)
        assert env["ANTHROPIC_API_KEY"] == "test-token-123"
        assert env["ANTHROPIC_BASE_URL"] == "https://proxy.example.com"

    def test_validate_claude_auth_missing_token(self):
        """Should return empty env when no auth token found."""
        from speckit_auto.auth import get_claude_env

        env = get_claude_env({})
        assert "ANTHROPIC_API_KEY" not in env

    def test_validate_claude_auth_direct_api_key(self):
        """Should use ANTHROPIC_API_KEY directly if present."""
        from speckit_auto.auth import get_claude_env

        settings = {"env": {"ANTHROPIC_API_KEY": "direct-key"}}
        env = get_claude_env(settings)
        assert env["ANTHROPIC_API_KEY"] == "direct-key"

    def test_token_ttl_warning_jwt(self):
        """Should warn if JWT token expires soon."""
        import base64
        import json
        import time

        from speckit_auto.auth import check_token_ttl

        # Create a JWT that expires in 5 minutes
        payload = {"exp": int(time.time()) + 300}
        payload_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
        fake_jwt = f"header.{payload_b64}.signature"

        warning = check_token_ttl(fake_jwt)
        assert warning is not None
        assert "expire" in warning.lower() or "minutes" in warning.lower()

    def test_token_ttl_no_warning_long_lived(self):
        """Should not warn if token has plenty of TTL."""
        import base64
        import json
        import time

        from speckit_auto.auth import check_token_ttl

        # Create a JWT that expires in 2 hours
        payload = {"exp": int(time.time()) + 7200}
        payload_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
        fake_jwt = f"header.{payload_b64}.signature"

        warning = check_token_ttl(fake_jwt)
        assert warning is None

    def test_token_ttl_opaque_token(self):
        """Should return None for non-JWT tokens (skip TTL check)."""
        from speckit_auto.auth import check_token_ttl

        assert check_token_ttl("opaque-token-not-jwt") is None

    def test_load_claude_settings_missing(self, tmp_path):
        """Should return empty dict when settings file missing."""
        from speckit_auto.auth import load_claude_settings

        settings = load_claude_settings(tmp_path / "nonexistent.json")
        assert settings == {}
